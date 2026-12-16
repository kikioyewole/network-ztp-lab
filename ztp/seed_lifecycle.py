"""Ensure the lifecycle custom fields exist and match the plan (safe to re-run)."""
import sys

import pynetbox

from netbox_client import get_client

FIELDS = [
    {
        "name": "lifecycle_state",
        "label": "Lifecycle state",
        "set": "lifecycle-states",
        "description": "Where the device is in its life; written only by the ZTP state machine",
        "choices": [
            ("ready", "Ready"),
            ("provisioning", "Provisioning"),
            ("validating", "Validating"),
            ("production", "Production"),
            ("maintenance", "Maintenance"),
            ("unhealthy", "Unhealthy"),
            ("recovering", "Recovering"),
            ("failed", "Failed"),
        ],
    },
    {
        "name": "provisioning_stage",
        "label": "Provisioning stage",
        "set": "provisioning-stages",
        "description": "Stage inside Provisioning, empty otherwise; written only by the ZTP state machine",
        "choices": [
            ("serial_check", "SerialCheck"),
            ("init_config", "InitConfig"),
            ("os_check", "OSCheck"),
            ("full_config", "FullConfig"),
        ],
    },
]


def ensure_choice_set(nb, name, choices):
    wanted = [[value, label] for value, label in choices]
    found = nb.extras.custom_field_choice_sets.get(name=name)
    if found is None:
        found = nb.extras.custom_field_choice_sets.create(name=name, extra_choices=wanted)
        print(f"choice set created: {name}")
    elif [list(c) for c in found.extra_choices] != wanted:
        found.extra_choices = wanted
        found.save()
        print(f"choice set updated: {name}")
    else:
        print(f"choice set exists: {name}")
    return found


def ensure_field(nb, spec, choice_set):
    field = nb.extras.custom_fields.get(name=spec["name"])
    if field is None:
        nb.extras.custom_fields.create(
            name=spec["name"],
            label=spec["label"],
            type="select",
            object_types=["dcim.device"],
            choice_set=choice_set.id,
            required=False,
            description=spec["description"],
        )
        print(f"custom field created: {spec['name']}")
        return
    changed = False
    if field.label != spec["label"]:
        field.label = spec["label"]
        changed = True
    if field.description != spec["description"]:
        field.description = spec["description"]
        changed = True
    if field.choice_set.id != choice_set.id:
        field.choice_set = choice_set.id
        changed = True
    if changed:
        field.save()
        print(f"custom field updated: {spec['name']}")
    else:
        print(f"custom field exists: {spec['name']}")


def ensure_datetime_field(nb, name, label, description):
    field = nb.extras.custom_fields.get(name=name)
    if field is None:
        nb.extras.custom_fields.create(
            name=name,
            label=label,
            type="datetime",
            object_types=["dcim.device"],
            required=False,
            description=description,
        )
        print(f"custom field created: {name}")
    else:
        print(f"custom field exists: {name}")


def ensure_text_field(nb, name, label, description, object_type):
    field = nb.extras.custom_fields.get(name=name)
    if field is None:
        nb.extras.custom_fields.create(
            name=name,
            label=label,
            type="text",
            object_types=[object_type],
            required=False,
            description=description,
        )
        print(f"custom field created: {name}")
    else:
        print(f"custom field exists: {name}")


def main():
    nb = get_client(write=True)
    try:
        for spec in FIELDS:
            choice_set = ensure_choice_set(nb, spec["set"], spec["choices"])
            ensure_field(nb, spec, choice_set)
        ensure_datetime_field(
            nb, "maintenance_until", "Maintenance until",
            "Deadline for the current Maintenance; written only by the ZTP state machine",
        )
        ensure_datetime_field(
            nb, "stage_deadline", "Stage deadline",
            "Deadline for the current provisioning stage; written only by the ZTP state machine",
        )
        ensure_text_field(
            nb, "target_ios", "Target IOS",
            "IOS version a device of this type should run, as printed by show version",
            "dcim.devicetype",
        )
    except pynetbox.RequestError as err:
        print(f"NetBox refused the request: {err.error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
