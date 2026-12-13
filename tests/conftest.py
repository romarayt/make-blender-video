import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "make-blender-video"
SKILLS = sorted(p.parent for p in ROOT.glob("skills/*/SKILL.md"))
sys.path.insert(0, str(SKILL / "scripts"))
