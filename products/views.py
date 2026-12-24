from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import CartModel, ProductModel


def home(request):
    query = request.GET.get("q", "").strip()
    products = ProductModel.objects.all().order_by("-id")

    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(desc__icontains=query)
        )

    return render(
        request,
        "home.html",
        {
            "products": products,
            "search_query": query,
            "result_count": products.count(),
        },
    )


def cart_detail(request, product_id):
    detail = get_object_or_404(ProductModel, id=product_id)
    related_products = ProductModel.objects.exclude(id=product_id).order_by("-id")[:4]
    return render(
        request,
        "detail.html",
        {"detail": detail, "related_products": related_products},
    )


@login_required(login_url="/account/login/")
def add_to_cart(request, product_id):
    product = get_object_or_404(ProductModel, id=product_id)
    cart_item, created = CartModel.objects.get_or_create(user=request.user, product=product)

    if not created:
        cart_item.quantity += 1
    else:
        cart_item.quantity = 1

    cart_item.save()
    messages.success(request, f"{product.name} added to your cart.")
    return redirect("order_list")


@require_POST
@login_required(login_url="/account/login/")
def add_to_cart_ajax(request):
    """AJAX endpoint for adding products to cart without page reload."""
    product_id = request.POST.get("product_id")
    if not product_id or not str(product_id).isdigit():
        return JsonResponse(
            {"success": False, "message": "Valid Product ID is required."}, status=400
        )

    try:
        product = ProductModel.objects.get(id=int(product_id))
    except ProductModel.DoesNotExist:
        return JsonResponse(
            {"success": False, "message": "Product not found."}, status=404
        )

    cart_item, created = CartModel.objects.get_or_create(user=request.user, product=product)
    if not created:
        cart_item.quantity += 1
    else:
        cart_item.quantity = 1
    cart_item.save()

    total_count = (
        CartModel.objects.filter(user=request.user).aggregate(total=Sum("quantity"))["total"]
        or 0
    )
    return JsonResponse(
        {
            "success": True,
            "message": f"{product.name} added to cart!",
            "product_name": product.name,
            "cart_count": total_count,
        }
    )


@login_required(login_url="/account/login/")
def order_list(request):
    items = CartModel.objects.filter(user=request.user).select_related("product")
    total_price = sum(item.total_price() for item in items)
    return render(request, "order_list.html", {"items": items, "total": total_price})


@require_POST
@login_required(login_url="/account/login/")
def update_quantity(request, product_id):
    cart_item = get_object_or_404(CartModel, user=request.user, product_id=product_id)
    action = request.POST.get("action")

    if action == "increase":
        cart_item.quantity += 1
        cart_item.save()
    elif action == "decrease":
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
            cart_item.save()
        else:
            cart_item.delete()

    return redirect("order_list")


@require_POST
@login_required(login_url="/account/login/")
def remove_from_cart(request, product_id):
    CartModel.objects.filter(user=request.user, product_id=product_id).delete()
    messages.info(request, "Item removed from your cart.")
    return redirect("order_list")
