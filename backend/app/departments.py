"""Fictional internal routing destinations; no external agency integration."""

DEPARTMENTS = {
    "municipal_drainage": "Municipal drainage and sewage",
    "municipal_roads": "Municipal roads",
    "municipal_sanitation": "Municipal sanitation",
    "water_services": "Water services",
    "street_lighting": "Street lighting",
    "municipal_review": "Municipal general review",
}

CATEGORY_DEPARTMENT = {
    "drainage_sewage": "municipal_drainage",
    "roads": "municipal_roads",
    "sanitation": "municipal_sanitation",
    "water": "water_services",
    "lighting": "street_lighting",
    "other": "municipal_review",
}


def department_for_category(category):
    return CATEGORY_DEPARTMENT.get(category, "municipal_review")
