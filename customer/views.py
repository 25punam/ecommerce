from decimal import Decimal, InvalidOperation

from products.models import ProductModel
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response


@api_view(["POST"])
@permission_classes([IsAdminUser])
def create_product(request):
    name = (request.data.get("name") or "").strip()
    desc = (request.data.get("desc") or "").strip()
    price_raw = request.data.get("price")
    image = request.FILES.get("image")

    if not name or not desc or price_raw is None:
        return Response(
            {"error": "name, desc, and price are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        price = Decimal(str(price_raw))
        if price <= 0:
            raise InvalidOperation()
    except (InvalidOperation, ValueError):
        return Response(
            {"error": "price must be a positive number."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    product = ProductModel.objects.create(name=name, desc=desc, price=price, image=image)
    return Response(
        {"message": "Product created successfully", "id": product.id},
        status=status.HTTP_201_CREATED,
    )


@api_view(["DELETE", "POST"])
@permission_classes([IsAdminUser])
def delete_product(request, id=None):
    product_id = id or request.data.get("id")

    if not product_id:
        return Response(
            {"error": "Product ID is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    deleted_count, _ = ProductModel.objects.filter(id=product_id).delete()

    if deleted_count == 0:
        return Response(
            {"message": "Product already deleted or not found"},
            status=status.HTTP_404_NOT_FOUND,
        )

    return Response(
        {"message": "Product deleted successfully"},
        status=status.HTTP_200_OK,
    )
