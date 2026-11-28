from typing import Any, Dict, List


def make_label(text: str, lcid: int = 1033) -> Dict[str, Any]:
    return {
        "@odata.type": "Microsoft.Dynamics.CRM.Label",
        "LocalizedLabels": [
            {
                "@odata.type": "Microsoft.Dynamics.CRM.LocalizedLabel",
                "Label": text,
                "LanguageCode": lcid,
            }
        ],
    }


def build_attribute_payload(attr: Dict[str, Any]) -> Dict[str, Any]:
    attr_type = attr["type"]
    schema_name = attr["schema_name"]
    display_name = attr["display_name"]
    is_primary = bool(attr.get("is_primary", False))

    base: Dict[str, Any] = {
        "SchemaName": schema_name,
        "DisplayName": make_label(display_name),
        "Description": make_label(attr.get("description", display_name)),
        "RequiredLevel": {
            "Value": "ApplicationRequired" if is_primary else "None",
            "CanBeChanged": True,
        },
    }

    if attr_type == "String":
        base.update(
            {
                "@odata.type": "Microsoft.Dynamics.CRM.StringAttributeMetadata",
                "FormatName": {"Value": "Text"},
                "MaxLength": int(attr.get("max_length", 200)),
                "IsPrimaryName": is_primary,
            }
        )
    elif attr_type == "Memo":
        base.update(
            {
                "@odata.type": "Microsoft.Dynamics.CRM.MemoAttributeMetadata",
                "Format": "Text",
                "MaxLength": int(attr.get("max_length", 10000)),
            }
        )
    elif attr_type == "Boolean":
        base.update(
            {
                "@odata.type": "Microsoft.Dynamics.CRM.BooleanAttributeMetadata",
                "DefaultValue": True,
                "OptionSet": {
                    "@odata.type": "Microsoft.Dynamics.CRM.BooleanOptionSetMetadata",
                    "TrueOption": {"Value": 1, "Label": make_label("Yes")},
                    "FalseOption": {"Value": 0, "Label": make_label("No")},
                },
            }
        )
    elif attr_type == "Integer":
        base.update(
            {
                "@odata.type": "Microsoft.Dynamics.CRM.IntegerAttributeMetadata",
                "Format": "None",
                "MinValue": 0,
                "MaxValue": 100,
            }
        )
    elif attr_type == "Decimal":
        base.update(
            {
                "@odata.type": "Microsoft.Dynamics.CRM.DecimalAttributeMetadata",
                "Precision": 2,
                "MinValue": 0.0,
                "MaxValue": 100000000.0,
            }
        )
    elif attr_type == "Picklist":
        options_payload = [
            {
                "Value": int(opt["value"]),
                "Label": make_label(opt["label"]),
            }
            for opt in attr.get("options", [])
        ]
        base.update(
            {
                "@odata.type": "Microsoft.Dynamics.CRM.PicklistAttributeMetadata",
                "OptionSet": {
                    "@odata.type": "Microsoft.Dynamics.CRM.OptionSetMetadata",
                    "IsGlobal": False,
                    "OptionSetType": "Picklist",
                    "Options": options_payload,
                },
            }
        )
    else:
        raise ValueError(f"Unsupported attribute type in manifest: {attr_type}")

    return base


def build_entity_payload(table_spec: Dict[str, Any]) -> Dict[str, Any]:
    attributes: List[Dict[str, Any]] = table_spec["attributes"]
    primary_attrs = [a for a in attributes if a.get("is_primary")]
    if len(primary_attrs) != 1:
        raise ValueError(f"Table {table_spec['schema_name']} must define exactly one is_primary=true String attribute.")

    primary_payload = build_attribute_payload(primary_attrs[0])

    return {
        "@odata.type": "Microsoft.Dynamics.CRM.EntityMetadata",
        "SchemaName": table_spec["schema_name"],
        "DisplayName": make_label(table_spec["display_name"]),
        "DisplayCollectionName": make_label(table_spec["plural_name"]),
        "Description": make_label(table_spec.get("description", table_spec["display_name"])),
        "OwnershipType": "UserOwned",
        "IsActivity": False,
        "HasActivities": False,
        "HasNotes": True,
        "IsAuditEnabled": {"Value": True, "CanBeChanged": True},
        "Attributes": [primary_payload],
    }


def build_one_to_many_relationship_payload(rel_spec: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "@odata.type": "Microsoft.Dynamics.CRM.OneToManyRelationshipMetadata",
        "SchemaName": rel_spec["schema_name"],
        "ReferencedEntity": rel_spec["parent_entity"],
        "ReferencingEntity": rel_spec["child_entity"],
        "Lookup": {
            "@odata.type": "Microsoft.Dynamics.CRM.LookupAttributeMetadata",
            "SchemaName": rel_spec["lookup_schema_name"],
            "DisplayName": make_label(rel_spec["lookup_display_name"]),
            "RequiredLevel": {"Value": "None", "CanBeChanged": True},
        },
        "CascadeConfiguration": {
            "Assign": "NoCascade",
            "Delete": "RemoveLink",
            "Merge": "NoCascade",
            "Reparent": "NoCascade",
            "Share": "NoCascade",
            "Unshare": "NoCascade",
        },
    }
