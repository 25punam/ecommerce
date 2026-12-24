import hashlib
import hmac
import uuid

import razorpay
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from products.models import CartModel, Order

from .forms import CheckoutForm
from .models import CustomerPaymentDetails


def _clear_payment_session(request) -> None:
    for key in ("razorpay_order_id", "order_id", "customer_email", "customer_name"):
        request.session.pop(key, None)


@login_required(login_url="/account/login/")
def checkout(request):
    cart_items = CartModel.objects.filter(user=request.user).select_related("product")
    total_price = sum(item.total_price() for item in cart_items)

    if request.method == "POST":
        if not cart_items.exists():
            messages.error(request, "Your cart is empty. Please add items before checking out.")
            return redirect("order_list")

        form = CheckoutForm(request.POST)

        if form.is_valid():
            first_name = form.cleaned_data.get("first_name")
            last_name = form.cleaned_data.get("last_name")
            email = form.cleaned_data.get("email")
            address = form.cleaned_data.get("address")
            city = form.cleaned_data.get("city")
            state = form.cleaned_data.get("state")
            zip_code = form.cleaned_data.get("zip_code")
            payment_method = form.cleaned_data.get("payment_method")

            order = Order.objects.create(
                cart=cart_items.first(),
                quantity=sum(item.quantity for item in cart_items),
                status="Pending",
            )

            transaction_id = str(uuid.uuid4())

            CustomerPaymentDetails.objects.create(
                order=order,
                user=request.user,
                first_name=first_name,
                last_name=last_name,
                email=email,
                amount=total_price,
                payment_date=timezone.now(),
                transaction_id=transaction_id,
                status="Pending",
                address=address,
                shipping_address=f"{address}, {city}, {state} - {zip_code}",
                zip_code=zip_code,
                city=city,
                state=state,
                payment_method=payment_method,
            )

            # Send order received email (safe fallback to console in DEBUG)
            try:
                send_mail(
                    "Order Confirmation - Your Order Has Been Received",
                    (
                        f"Hello {first_name} {last_name},\n\n"
                        f"Thank you for your order! It is awaiting payment.\n\n"
                        f"Order ID: {order.id}\n"
                        f"Transaction ID: {transaction_id}\n"
                        f"Total Amount: ₹{total_price}\n\n"
                        f"Shipping Address:\n{address}\n{city}, {state} {zip_code}\n\n"
                        f"Best regards,\nShopNest Team"
                    ),
                    settings.DEFAULT_FROM_EMAIL,
                    [email],
                    fail_silently=False,
                )
            except Exception:
                messages.warning(
                    request, "Order created, but email notification could not be sent."
                )

            if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
                messages.error(request, "Payment gateway is not configured. Please contact support.")
                return redirect("order_list")

            amount_paise = int(total_price * 100)

            try:
                client = razorpay.Client(
                    auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
                )
                payment = client.order.create(
                    {
                        "amount": amount_paise,
                        "currency": "INR",
                        "payment_capture": "1",
                    }
                )

                request.session["razorpay_order_id"] = payment["id"]
                request.session["order_id"] = order.id
                request.session["customer_email"] = email
                request.session["customer_name"] = f"{first_name} {last_name}"

                return render(
                    request,
                    "payment.html",
                    {
                        "payment": payment,
                        "amount": total_price,
                        "amount_paise": amount_paise,
                        "order_id": payment["id"],
                        "razorpay_key_id": settings.RAZORPAY_KEY_ID,
                        "user": request.user,
                        "customer_name": f"{first_name} {last_name}",
                        "customer_email": email,
                        "order": order,
                    },
                )
            except Exception:
                messages.error(request, "Could not initiate payment with Razorpay. Please try again.")
                return redirect("order_list")
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field.replace('_', ' ').title()}: {error}")
    else:
        form = CheckoutForm(initial={"email": request.user.email})

    return render(
        request,
        "checkout.html",
        {
            "form": form,
            "cart_items": cart_items,
            "total_price": total_price,
        },
    )


@require_POST
@login_required(login_url="/account/login/")
def payment_success(request):
    """Verify Razorpay signature and complete the order."""
    razorpay_order_id = request.POST.get("razorpay_order_id", "")
    razorpay_payment_id = request.POST.get("razorpay_payment_id", "")
    razorpay_signature = request.POST.get("razorpay_signature", "")

    session_order_id = request.session.get("razorpay_order_id")
    db_order_id = request.session.get("order_id")

    if not session_order_id or not db_order_id or razorpay_order_id != session_order_id:
        messages.error(request, "Payment session mismatch. Please try again.")
        return redirect("order_list")

    payment_details = {
        "razorpay_order_id": razorpay_order_id,
        "razorpay_payment_id": razorpay_payment_id,
    }

    is_valid = verify_razorpay_signature(
        payment_details,
        razorpay_signature,
        settings.RAZORPAY_KEY_SECRET,
    )

    if not is_valid:
        messages.error(request, "Payment signature verification failed.")
        return redirect("order_list")

    try:
        payment_record = CustomerPaymentDetails.objects.select_related("order").get(
            order_id=db_order_id,
            user=request.user,
        )
    except CustomerPaymentDetails.DoesNotExist:
        messages.error(request, "Payment verified, but order record was not found.")
        return redirect("order_list")

    payment_record.status = "Completed"
    payment_record.transaction_id = razorpay_payment_id
    payment_record.save()

    payment_record.order.status = "Paid"
    payment_record.order.save()

    CartModel.objects.filter(user=request.user).delete()
    _clear_payment_session(request)
    request.session.save()

    messages.success(request, "Payment successful! Thank you for your order.")
    return render(
        request,
        "order_success.html",
        {
            "order": payment_record.order,
            "payment": payment_record,
        },
    )


def payment_cancel(request):
    """Handle payment cancellation cleanly."""
    _clear_payment_session(request)
    request.session.save()
    messages.info(request, "Payment cancelled. You can continue shopping anytime.")
    return redirect("home")


@login_required(login_url="/account/login/")
def order_success(request):
    """Fallback order success page."""
    return render(request, "order_success.html")


def verify_razorpay_signature(payment_details, razorpay_signature, secret_key):
    """Constant-time HMAC-SHA256 verification for Razorpay signatures."""
    if not secret_key or not razorpay_signature:
        return False
    try:
        message = f"{payment_details['razorpay_order_id']}|{payment_details['razorpay_payment_id']}"
        expected = hmac.new(
            secret_key.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, razorpay_signature)
    except Exception:
        return False
