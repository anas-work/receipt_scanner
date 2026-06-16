def build_json(
    document,
    product,
    vehicle_license_plate,
    net_weight_kg,
):

    return {
        "document": document,
        "product": product,
        "vehicle_license_plate": vehicle_license_plate,
        "net_weight_kg": net_weight_kg,
    }