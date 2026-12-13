import re
from rest_framework import serializers


PHONE_REGEX = re.compile(r"^\+?[1-9]\d{9,14}$")
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$")


def validate_phone_number(value: str) -> str:
    cleaned = re.sub(r"[\s-]+", "", value.strip())
    if not PHONE_REGEX.match(cleaned):
        raise serializers.ValidationError("Enter a valid phone number with country code (e.g. +919876543210).")
    return cleaned


def validate_gstin(value: str) -> str:
    cleaned = value.strip().upper()
    if cleaned and not GSTIN_REGEX.match(cleaned):
        raise serializers.ValidationError("Invalid 15-character GSTIN format.")
    return cleaned


def validate_pan(value: str) -> str:
    cleaned = value.strip().upper()
    if cleaned and not PAN_REGEX.match(cleaned):
        raise serializers.ValidationError("Invalid 10-character PAN format.")
    return cleaned
