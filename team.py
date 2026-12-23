"""Project team and CMS identifiers."""

from oel_instance import stamp


MEMBERS = (
    ("Abdul Mohiz", "534658"),
    ("Alyan Khan", "534664"),
    ("Ammar Hassan", "534672"),
)
CMS_IDS = tuple(cms for _, cms in MEMBERS)
STAMP = stamp(MEMBERS)
