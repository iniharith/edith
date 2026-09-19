"""Safe placeholder cells defining the initial Matrix surface area."""
from edith.core.cell import CellResult
from edith.core.state import TaskState

class NamedCell:
    def __init__(self, name: str) -> None:
        self.name = name
    def run(self, state: TaskState) -> CellResult:
        return CellResult(self.name, True, f"{self.name} is scaffolded; adapter not configured")

INITIAL_CELL_NAMES = (
    "text_perception", "speech_perception", "image_perception", "screen_perception",
    "executive", "planner", "web_intelligence", "memory", "experience", "skills",
    "experiments", "coding", "browser_control", "computer_control", "vision",
    "voice", "emotion", "humor", "safety", "permissions", "verification",
)
