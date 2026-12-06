import tomllib
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_distribution_package_and_entry_point_use_assignment_inator_identity():
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as project_file:
        project = tomllib.load(project_file)

    assert project["project"]["name"] == "assignment-inator"
    assert project["project"]["scripts"] == {
        "assignment-inator": "assignment_inator.cli:main"
    }
    assert project["tool"]["setuptools"]["packages"]["find"]["include"] == [
        "assignment_inator*"
    ]
    assert (PROJECT_ROOT / "src" / "assignment_inator").is_dir()
    assert not (PROJECT_ROOT / "src" / "task_assigninator").exists()
    assert (PROJECT_ROOT / "assignment-inator.py").is_file()
    assert not (PROJECT_ROOT / "task-assigninator.py").exists()