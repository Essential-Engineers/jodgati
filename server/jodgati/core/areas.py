"""Approximate industrial-area centres used for search, never street addresses.

Hingna and Butibori are the centres of the MIDC estate polygons in OpenStreetMap
(way 204387283 "MIDC", Hingna; way 771415041 "Maharashtra Industrial Development
Corporation", Butibori), fetched 17 Dec 2026. Data (c) OpenStreetMap contributors, ODbL.
MIHAN and Wanadongri are approximate locality centres.
"""
AREAS = {
    "Hingna MIDC": (21.1102, 78.9939),
    "Wanadongri": (21.0890, 78.9990),
    "Butibori MIDC": (20.9342, 78.9511),
    "MIHAN": (21.0560, 79.0320),
}
