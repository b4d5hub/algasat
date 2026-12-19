from django.core.management.base import BaseCommand

from processing import layers as L


class Command(BaseCommand):
    help = "List dataset IDs, versions, variables and units of the products to resolve (Toolbox describe)."

    def handle(self, *args, **options):
        import copernicusmarine
        for env_name, product_id in L.PRODUCTS_TO_RESOLVE.items():
            self.stdout.write(f"\n== {product_id}  (sets {env_name})")
            catalogue = copernicusmarine.describe(product_id=product_id, disable_progress_bar=True)
            for product in catalogue.products:
                for ds in product.datasets:
                    version = ds.versions[-1]
                    variables = sorted({f"{v.short_name} [{v.units}]" for part in version.parts
                                        for service in part.services for v in service.variables})
                    self.stdout.write(f"- {ds.dataset_id}  version={version.label}\n    {', '.join(variables)[:600]}")
        self.stdout.write("\nPut the chosen IDs in .env (ALGASAT_SST_NRT_DATASET_ID, ALGASAT_SST_REP_DATASET_ID, "
                          "ALGASAT_SPM_MY_DATASET_ID) and check ALGASAT_SST_VARIABLE.")
