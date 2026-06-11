from pathlib import Path


def test_project_skeleton_exists():
    root = Path(__file__).resolve().parents[1]

    expected_paths = [
        "README.md",
        "requirements.txt",
        ".env.example",
        ".gitignore",
        "config/settings.example.yaml",
        "src/__init__.py",
        "docs",
        "scripts",
        "tests",
    ]

    for path in expected_paths:
        assert (root / path).exists()

