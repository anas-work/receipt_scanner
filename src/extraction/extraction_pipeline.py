from src.extraction.field_extractors import (
    extract_product,
    extract_vehicle_plate,
    extract_net_weight,
)

from src.extraction.json_builder import (
    build_json
)


class ExtractionPipeline:

    @staticmethod
    def process(
        document_name,
        text
    ):

        product = (
            extract_product(text)
        )

        plate = (
            extract_vehicle_plate(text)
        )

        weight = (
            extract_net_weight(text)
        )

        return build_json(
            document=document_name,
            product=product,
            vehicle_license_plate=plate,
            net_weight_kg=weight,
        )