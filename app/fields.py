"""Admin defined fields: profile fields and drive questions."""
from . import validation as v
from .models import FIELD_TYPES


def clean_value(field, raw):
    """Validates one answer according to the field's type."""
    label = field.label
    kind = field.field_type
    if kind == "textarea":
        return v.long_text(raw, label, 2000, required=field.required)
    if kind == "number":
        value = v.number(raw, label, -1e9, 1e9, required=field.required)
        return "" if value is None else f"{value:g}"
    if kind == "date":
        value = v.a_date(raw, label, required=field.required)
        return value.isoformat() if value else ""
    if kind in ("select", "yesno"):
        value = (raw or "").strip()
        if not value:
            if field.required:
                raise ValueError(f"{label} is required.")
            return ""
        allowed = field.option_list if kind == "select" else ["Yes", "No"]
        return v.choice(value, "option for " + label, allowed)
    if kind == "url":
        return v.url(raw, label, required=field.required)
    return v.text(raw, label, 200, required=field.required)


def read_values(fields, form, prefix):
    """Returns {field: value}; errors go into form.errors under the input's name."""
    values = {}
    for f in fields:
        value = form.check(f"{prefix}{f.id}", lambda raw, f=f: clean_value(f, raw))
        if value is not None:
            values[f] = value
    return values


def fill_field(field, form):
    """Copies the add/edit field form into a ProfileField or DriveQuestion. Errors go into form.errors."""
    label = form.check("label", v.text, "Label", 120, min_len=2)
    kind = form.check("field_type", v.choice, "answer type", list(FIELD_TYPES))
    options = form.check("options", v.line_list, "Dropdown")
    position = form.check("position", v.whole_number, "Order", 0, 999, required=False, default=0)
    if kind == "select" and options == []:
        form.error("options", "Add at least two options for a dropdown, one per line.")
    elif kind == "select" and options and len(options) < 2:
        form.error("options", "Add at least two options for a dropdown, one per line.")
    if not form.ok:
        return False
    field.label, field.field_type, field.position = label, kind, position
    field.options = "\n".join(options) if kind == "select" else ""
    field.required = bool(form.data.get("required"))
    return True
