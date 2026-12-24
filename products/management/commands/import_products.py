import requests
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from products.models import ProductModel


class Command(BaseCommand):
    help = "Import sample products from DummyJSON API (skips existing product names)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=30,
            help="Maximum number of products to fetch (default: 30).",
        )

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit <= 0:
            raise CommandError("--limit must be a positive integer.")

        api_url = f"https://dummyjson.com/products?limit={limit}"
        try:
            response = requests.get(api_url, timeout=15)
            response.raise_for_status()
            products = response.json().get("products", [])
        except requests.RequestException as exc:
            raise CommandError(f"Failed to fetch products: {exc}") from exc

        created_count = 0
        skipped_count = 0

        for item in products:
            name = (item.get("title") or "").strip()
            if not name:
                continue

            if ProductModel.objects.filter(name=name).exists():
                skipped_count += 1
                continue

            product = ProductModel(
                name=name,
                price=item.get("price", 0),
                desc=item.get("description", ""),
            )

            image_url = item.get("thumbnail")
            if image_url:
                try:
                    img_resp = requests.get(image_url, timeout=10)
                    if img_resp.status_code == 200:
                        file_name = image_url.split("/")[-1].split("?")[0] or "product.jpg"
                        product.image.save(file_name, ContentFile(img_resp.content), save=False)
                except requests.RequestException:
                    self.stderr.write(f"Could not download image for: {name}")

            product.save()
            created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Done: {created_count} imported, {skipped_count} skipped (already existed)."
            )
        )
