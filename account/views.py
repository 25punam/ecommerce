import json

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


def user_login(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            request.session["username"] = user.username
            messages.success(request, f"Welcome back, {user.username}!")

            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(next_url)
            return redirect("home")

        messages.error(request, "Invalid username or password. Please try again.")
        return redirect("user_login")

    return render(request, "login.html")


def user_register(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")

        has_errors = False

        if not username:
            messages.error(request, "Username is required.")
            has_errors = True
        elif len(username) < 3:
            messages.error(request, "Username must be at least 3 characters.")
            has_errors = True

        if not email:
            messages.error(request, "Email is required.")
            has_errors = True
        else:
            try:
                validate_email(email)
            except ValidationError:
                messages.error(request, "Please enter a valid email address.")
                has_errors = True

        if not password:
            messages.error(request, "Password is required.")
            has_errors = True
        elif len(password) < 6:
            messages.error(request, "Password must be at least 6 characters long.")
            has_errors = True

        if not has_errors and User.objects.filter(username__iexact=username).exists():
            messages.error(request, "Username already taken. Please choose another one.")
            has_errors = True

        if not has_errors and User.objects.filter(email__iexact=email).exists():
            messages.error(request, "Email already registered. Please use another email.")
            has_errors = True

        if has_errors:
            return redirect("user_register")

        try:
            user = User.objects.create_user(
                username=username,
                password=password,
                email=email,
            )
            login(request, user)
            request.session["username"] = user.username
            messages.success(request, f"Welcome {username}! Your account has been created.")
            return redirect("home")
        except Exception:
            messages.error(request, "An error occurred during registration. Please try again.")
            return redirect("user_register")

    return render(request, "register.html")


@require_POST
def check_username_availability(request):
    """AJAX endpoint to check if username is available."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"available": False, "message": "Invalid request."}, status=400)

    username = data.get("username", "").strip()
    if not username:
        return JsonResponse({"available": False, "message": "Username is required."})
    if len(username) < 3:
        return JsonResponse(
            {"available": False, "message": "Username must be at least 3 characters."}
        )
    if User.objects.filter(username__iexact=username).exists():
        return JsonResponse({"available": False, "message": "Username already taken."})

    return JsonResponse({"available": True, "message": "Username is available!"})


@require_POST
def check_email_availability(request):
    """AJAX endpoint to check if email is available."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"available": False, "message": "Invalid request."}, status=400)

    email = data.get("email", "").strip()
    if not email:
        return JsonResponse({"available": False, "message": "Email is required."})

    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({"available": False, "message": "Please enter a valid email address."})

    if User.objects.filter(email__iexact=email).exists():
        return JsonResponse({"available": False, "message": "Email already registered."})

    return JsonResponse({"available": True, "message": "Email is available!"})


@require_POST
def user_logout(request):
    """Log out the user via POST and redirect to homepage."""
    logout(request)
    request.session.flush()
    messages.success(request, "You have been logged out successfully.")
    return redirect("home")
