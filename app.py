from datetime import datetime, date, time, timedelta
from typing import Optional
import os
import json
import stripe
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from supabase import create_client, Client

from config import Config
from agents.tts import ElevenLabsTTS  # ElevenLabs integration kept intact

# ---------------------------------------------------------------------------
# App & client setup
# ---------------------------------------------------------------------------

app = FastAPI(title="AI Voice Booking System")

supabase: Client = create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY)
stripe.api_key = Config.STRIPE_SECRET_KEY

# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _ok(data) -> JSONResponse:
    """Standard success envelope."""
    return JSONResponse(content={"success": True, "data": data})


def _err(message: str, status: int = 400) -> JSONResponse:
    """Standard error envelope."""
    return JSONResponse(status_code=status, content={"success": False, "error": message})


def _parse_slots(open_time: str, close_time: str, duration_mins: int) -> list[str]:
    """
    Generate time slots between open_time and close_time with the given
    service duration as the step size (HH:MM string format).
    """
    fmt = "%H:%M"
    start = datetime.strptime(open_time[:5], fmt)
    end = datetime.strptime(close_time[:5], fmt)
    slots = []
    current = start
    while current + timedelta(minutes=duration_mins) <= end:
        slots.append(current.strftime(fmt))
        current += timedelta(minutes=duration_mins)
    return slots


# ---------------------------------------------------------------------------
# 1. GET /health  – simple liveness probe
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# 2. POST /api/get-services
# ---------------------------------------------------------------------------

@app.post("/api/get-services")
async def get_services(request: Request):
    """Return the list of services for a given business."""
    body = await request.json()
    business_id = body.get("business_id")

    try:
        query = supabase.table("services").select("*")
        if business_id:
            query = query.eq("business_id", business_id)
        result = query.execute()
        return _ok(result.data)
    except Exception as e:
        return _err(str(e), status=500)


# ---------------------------------------------------------------------------
# 3. POST /api/check-availability
# ---------------------------------------------------------------------------

@app.post("/api/check-availability")
async def check_availability(request: Request):
    """
    Return open time slots for a service on a requested date.

    Expected body:
        {
            "business_id": "...",
            "service_id":  "...",
            "date":        "YYYY-MM-DD"
        }
    """
    body = await request.json()
    business_id = body.get("business_id")
    service_id  = body.get("service_id")
    date_str    = body.get("date")

    if not all([business_id, service_id, date_str]):
        return _err("business_id, service_id, and date are required.")

    try:
        # Parse date and get day-of-week (0=Monday … 6=Sunday)
        booking_date = date.fromisoformat(date_str)
        day_of_week  = booking_date.strftime("%A")  # e.g. "Monday"

        # Fetch availability record for that day
        avail = (
            supabase.table("availability")
            .select("*")
            .eq("business_id", business_id)
            .eq("day_of_week", day_of_week)
            .execute()
        )
        if not avail.data or avail.data[0].get("is_closed"):
            return _ok({"available_slots": [], "message": f"Closed on {day_of_week}."})

        avail_row   = avail.data[0]
        open_time   = avail_row["open_time"]
        close_time  = avail_row["close_time"]

        # Fetch service duration
        svc = (
            supabase.table("services")
            .select("duration_mins")
            .eq("id", service_id)
            .single()
            .execute()
        )
        if not svc.data:
            return _err("Service not found.")
        duration_mins = svc.data["duration_mins"]

        # All theoretical slots
        all_slots = _parse_slots(open_time, close_time, duration_mins)

        # Fetch already-booked slots for that date
        booked = (
            supabase.table("bookings")
            .select("booking_time")
            .eq("business_id", business_id)
            .eq("service_id", service_id)
            .eq("booking_date", date_str)
            .in_("status", ["confirmed", "pending"])
            .execute()
        )
        booked_times = {row["booking_time"][:5] for row in (booked.data or [])}

        free_slots = [s for s in all_slots if s not in booked_times]
        return _ok({"date": date_str, "available_slots": free_slots})

    except ValueError:
        return _err("Invalid date format. Use YYYY-MM-DD.")
    except Exception as e:
        return _err(str(e), status=500)


# ---------------------------------------------------------------------------
# 4. POST /api/create-booking
# ---------------------------------------------------------------------------

@app.post("/api/create-booking")
async def create_booking(request: Request):
    """
    Insert a new booking row with status='pending'.

    Expected body:
        {
            "business_id":      "...",
            "service_id":       "...",
            "customer_name":    "...",
            "customer_email":   "...",
            "customer_phone":   "...",
            "booking_date":     "YYYY-MM-DD",
            "booking_time":     "HH:MM"
        }
    """
    body = await request.json()
    required = ["business_id", "service_id", "customer_name",
                "customer_email", "customer_phone", "booking_date", "booking_time"]
    missing = [f for f in required if not body.get(f)]
    if missing:
        return _err(f"Missing required fields: {', '.join(missing)}")

    try:
        record = {
            "business_id":    body["business_id"],
            "service_id":     body["service_id"],
            "customer_name":  body["customer_name"],
            "customer_email": body["customer_email"],
            "customer_phone": body["customer_phone"],
            "booking_date":   body["booking_date"],
            "booking_time":   body["booking_time"],
            "status":         "pending",
            "payment_status": "unpaid",
        }
        result = supabase.table("bookings").insert(record).execute()
        return _ok(result.data[0] if result.data else record)
    except Exception as e:
        return _err(str(e), status=500)


# ---------------------------------------------------------------------------
# 5. POST /api/send-payment-link
# ---------------------------------------------------------------------------

@app.post("/api/send-payment-link")
async def send_payment_link(request: Request):
    """
    Create a Stripe Checkout session and return the payment URL.

    Expected body:
        {
            "booking_id":     "...",
            "service_name":   "...",
            "amount_cents":   1500,           # e.g. $15.00
            "customer_email": "...",
            "success_url":    "https://...",  # optional, falls back to config
            "cancel_url":     "https://..."   # optional, falls back to config
        }
    """
    body = await request.json()
    booking_id    = body.get("booking_id")
    service_name  = body.get("service_name", "Service")
    amount_cents  = body.get("amount_cents")
    customer_email = body.get("customer_email")

    if not all([booking_id, amount_cents, customer_email]):
        return _err("booking_id, amount_cents, and customer_email are required.")

    success_url = body.get("success_url") or f"{Config.BASE_URL}/payment-success"
    cancel_url  = body.get("cancel_url")  or f"{Config.BASE_URL}/payment-cancel"

    try:
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": service_name},
                        "unit_amount": int(amount_cents),
                    },
                    "quantity": 1,
                }
            ],
            mode="payment",
            customer_email=customer_email,
            success_url=success_url + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=cancel_url,
            metadata={"booking_id": booking_id},
        )

        # Persist the Stripe session ID against the booking
        supabase.table("bookings").update(
            {"stripe_payment_id": session.id}
        ).eq("id", booking_id).execute()

        return _ok({"payment_url": session.url, "session_id": session.id})
    except stripe.error.StripeError as e:
        return _err(str(e), status=500)
    except Exception as e:
        return _err(str(e), status=500)


# ---------------------------------------------------------------------------
# 6. POST /api/confirm-booking
# ---------------------------------------------------------------------------

@app.post("/api/confirm-booking")
async def confirm_booking(request: Request):
    """
    Update booking status to 'confirmed' and payment_status to 'paid'
    after Stripe payment succeeds.

    Expected body (one of):
        { "booking_id": "..." }
        { "stripe_session_id": "..." }
    """
    body = await request.json()
    booking_id       = body.get("booking_id")
    stripe_session_id = body.get("stripe_session_id")

    if not booking_id and not stripe_session_id:
        return _err("Provide booking_id or stripe_session_id.")

    try:
        update_payload = {"status": "confirmed", "payment_status": "paid"}

        if booking_id:
            result = (
                supabase.table("bookings")
                .update(update_payload)
                .eq("id", booking_id)
                .execute()
            )
        else:
            # Look up booking by Stripe session ID
            lookup = (
                supabase.table("bookings")
                .select("id")
                .eq("stripe_payment_id", stripe_session_id)
                .single()
                .execute()
            )
            if not lookup.data:
                return _err("Booking not found for that Stripe session.", status=404)
            result = (
                supabase.table("bookings")
                .update(update_payload)
                .eq("id", lookup.data["id"])
                .execute()
            )

        return _ok(result.data[0] if result.data else {"message": "Booking confirmed."})
    except Exception as e:
        return _err(str(e), status=500)


# ---------------------------------------------------------------------------
# 7. POST /api/vapi/tools  – unified Vapi tool-call dispatcher
# ---------------------------------------------------------------------------

TOOL_HANDLERS = {}  # populated below


def vapi_tool(name: str):
    """Decorator to register a function as a Vapi tool handler."""
    def decorator(fn):
        TOOL_HANDLERS[name] = fn
        return fn
    return decorator


@vapi_tool("get_services")
async def _tool_get_services(args: dict) -> dict:
    business_id = args.get("business_id")
    query = supabase.table("services").select("id, name, duration_mins, price")
    if business_id:
        query = query.eq("business_id", business_id)
    result = query.execute()
    return {"services": result.data}


@vapi_tool("check_availability")
async def _tool_check_availability(args: dict) -> dict:
    # Re-use the HTTP handler logic by calling Supabase directly
    business_id   = args.get("business_id")
    service_id    = args.get("service_id")
    date_str      = args.get("date")

    booking_date = date.fromisoformat(date_str)
    day_of_week  = booking_date.strftime("%A")

    avail = (
        supabase.table("availability")
        .select("*")
        .eq("business_id", business_id)
        .eq("day_of_week", day_of_week)
        .execute()
    )
    if not avail.data or avail.data[0].get("is_closed"):
        return {"available_slots": [], "message": f"Closed on {day_of_week}."}

    avail_row  = avail.data[0]
    svc = (
        supabase.table("services")
        .select("duration_mins")
        .eq("id", service_id)
        .single()
        .execute()
    )
    duration_mins = svc.data["duration_mins"]
    all_slots     = _parse_slots(avail_row["open_time"], avail_row["close_time"], duration_mins)

    booked = (
        supabase.table("bookings")
        .select("booking_time")
        .eq("business_id", business_id)
        .eq("service_id", service_id)
        .eq("booking_date", date_str)
        .in_("status", ["confirmed", "pending"])
        .execute()
    )
    booked_times = {r["booking_time"][:5] for r in (booked.data or [])}
    return {"date": date_str, "available_slots": [s for s in all_slots if s not in booked_times]}


@vapi_tool("create_booking")
async def _tool_create_booking(args: dict) -> dict:
    record = {
        "business_id":    args["business_id"],
        "service_id":     args["service_id"],
        "customer_name":  args["customer_name"],
        "customer_email": args["customer_email"],
        "customer_phone": args.get("customer_phone", ""),
        "booking_date":   args["booking_date"],
        "booking_time":   args["booking_time"],
        "status":         "pending",
        "payment_status": "unpaid",
    }
    result = supabase.table("bookings").insert(record).execute()
    return result.data[0] if result.data else record


@vapi_tool("send_payment_link")
async def _tool_send_payment_link(args: dict) -> dict:
    session = stripe.checkout.Session.create(
        payment_method_types=["card"],
        line_items=[
            {
                "price_data": {
                    "currency": "usd",
                    "product_data": {"name": args.get("service_name", "Service")},
                    "unit_amount": int(args["amount_cents"]),
                },
                "quantity": 1,
            }
        ],
        mode="payment",
        customer_email=args["customer_email"],
        success_url=(args.get("success_url") or f"{Config.BASE_URL}/payment-success")
                    + "?session_id={CHECKOUT_SESSION_ID}",
        cancel_url=args.get("cancel_url") or f"{Config.BASE_URL}/payment-cancel",
        metadata={"booking_id": args["booking_id"]},
    )
    supabase.table("bookings").update(
        {"stripe_payment_id": session.id}
    ).eq("id", args["booking_id"]).execute()
    return {"payment_url": session.url, "session_id": session.id}


@vapi_tool("confirm_booking")
async def _tool_confirm_booking(args: dict) -> dict:
    update_payload = {"status": "confirmed", "payment_status": "paid"}
    booking_id = args.get("booking_id")
    if booking_id:
        result = supabase.table("bookings").update(update_payload).eq("id", booking_id).execute()
    else:
        lookup = (
            supabase.table("bookings")
            .select("id")
            .eq("stripe_payment_id", args["stripe_session_id"])
            .single()
            .execute()
        )
        result = supabase.table("bookings").update(update_payload).eq("id", lookup.data["id"]).execute()
    return result.data[0] if result.data else {"message": "Booking confirmed."}


@app.post("/api/vapi/tools")
async def vapi_tools(request: Request):
    """
    Single dispatcher for all Vapi tool calls.

    Vapi sends a payload shaped like:
        {
            "message": {
                "type": "tool-calls",
                "toolCallList": [
                    {
                        "id":       "call_abc123",
                        "type":     "function",
                        "function": {
                            "name":      "check_availability",
                            "arguments": { ... }
                        }
                    }
                ]
            }
        }

    We return:
        {
            "results": [
                { "toolCallId": "call_abc123", "result": { ... } }
            ]
        }
    """
    try:
        body        = await request.json()
        message     = body.get("message", {})
        tool_calls  = message.get("toolCallList", [])

        results = []
        for call in tool_calls:
            call_id  = call.get("id")
            fn_name  = call.get("function", {}).get("name")
            fn_args  = call.get("function", {}).get("arguments", {})

            handler = TOOL_HANDLERS.get(fn_name)
            if not handler:
                results.append({
                    "toolCallId": call_id,
                    "error": f"Unknown tool: {fn_name}",
                })
                continue

            try:
                result = await handler(fn_args)
                results.append({"toolCallId": call_id, "result": result})
            except Exception as e:
                results.append({"toolCallId": call_id, "error": str(e)})

        return JSONResponse(content={"results": results})

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    print(f"Starting AI Voice Booking System on port {Config.PORT}...")
    uvicorn.run(app, host="0.0.0.0", port=Config.PORT)
