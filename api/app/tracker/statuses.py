"""Tracker column configuration and allowed status transitions."""

from typing import Literal

type TrackerStatus = Literal[
    "Saved",
    "Applied",
    "Online Assessment",
    "Interview",
    "Offer",
    "Rejected",
    "Withdrawn",
]

DEFAULT_TRACKER_STATUSES: tuple[TrackerStatus, ...] = (
    "Saved",
    "Applied",
    "Online Assessment",
    "Interview",
    "Offer",
    "Rejected",
    "Withdrawn",
)

TRACKER_TRANSITIONS: dict[TrackerStatus, tuple[TrackerStatus, ...]] = {
    "Saved": ("Applied", "Withdrawn"),
    "Applied": (
        "Saved",
        "Online Assessment",
        "Interview",
        "Offer",
        "Rejected",
        "Withdrawn",
    ),
    "Online Assessment": ("Applied", "Interview", "Offer", "Rejected", "Withdrawn"),
    "Interview": ("Applied", "Online Assessment", "Offer", "Rejected", "Withdrawn"),
    "Offer": ("Applied", "Interview", "Rejected", "Withdrawn"),
    "Rejected": ("Saved", "Applied"),
    "Withdrawn": ("Saved", "Applied"),
}
