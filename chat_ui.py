"""Build complete A2UI reply surfaces for CityReport's administrator chat."""

import re
import uuid


def map_reply(reports):
    """Use saved locations, without asking the model to invent map data."""
    return {
        "answer": ("Otwórz mapę poniżej, aby zobaczyć lokalizacje wybranych zgłoszeń."
                   if reports else "Brak zgłoszeń do pokazania na mapie."),
        "map_reports": [{field: report.get(field) for field in
                         ("id", "title", "address", "latitude", "longitude", "status", "priority")}
                        for report in reports],
    }


def reply_surface(result, reports):
    surface_id = str(uuid.uuid4())
    if "answer" in result:
        answer = result["answer"]
        children = ["answer"]
        components = [{"id": "root", "component": "Column", "children": children},
                      {"id": "answer", "component": "Markdown", "text": answer}]
        if "map_reports" in result:
            children.append("report-map")
            components.append({"id": "report-map", "component": "ReportMap",
                               "reports": result["map_reports"]})
        by_id = {str(report["id"]): report for report in reports}
        for number in dict.fromkeys(re.findall(r"#\s*([0-9]+)\b", answer)):
            report = by_id.get(number)
            if report is None:
                continue
            component_id = f"report-{number}"
            children.append(component_id)
            components.append({"id": component_id, "component": "ReportLink",
                               "reportId": report["id"], "title": report["title"],
                               "status": report["status"]})
    else:
        components = [{"id": "root", "component": "PriorityReview", "proposal": result}]
    return [
        {"version": "v0.9.1", "createSurface": {"surfaceId": surface_id,
         "catalogId": "urn:cityreport:chat:v1"}},
        {"version": "v0.9.1", "updateComponents": {"surfaceId": surface_id,
         "components": components}},
    ]
