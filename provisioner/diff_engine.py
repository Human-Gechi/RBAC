from dataclasses import dataclass
from typing import Optional

@dataclass
class Diff:
    role: str
    object: str
    privilege: str

def compute_diff(desired, live) -> Diff:
    pass