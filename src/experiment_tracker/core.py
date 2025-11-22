import datetime
import json
import shutil
from pathlib import Path

import yaml


class ExperimentTracker:
    def __init__(self, root_dir: str = None):
        if root_dir is None:
            # Default to the parent of the src directory if not provided
            # Assuming src/experiment_tracker/core.py
            self.root_dir = Path(__file__).parent.parent.parent.resolve()
        else:
            self.root_dir = Path(root_dir).resolve()

        self.config = self._load_config()
        self.experiments_dir = self.root_dir / self.config.get("base_path", "experiments")
        self.current_experiment_file = self.experiments_dir / ".current"

        # Ensure directories exist
        self.experiments_dir.mkdir(parents=True, exist_ok=True)

    def _load_config(self) -> dict:
        config_path = self.root_dir / ".config" / "config.yaml"
        if config_path.exists():
            with open(config_path) as f:
                return yaml.safe_load(f)
        return {}

    def _get_current_experiment_id(self) -> str | None:
        if self.current_experiment_file.exists():
            return self.current_experiment_file.read_text().strip()
        return None

    def _set_current_experiment_id(self, experiment_id: str):
        self.current_experiment_file.write_text(experiment_id)

    def _clear_current_experiment_id(self):
        if self.current_experiment_file.exists():
            self.current_experiment_file.unlink()

    def _load_state(self, experiment_id: str) -> dict:
        state_path = self.experiments_dir / experiment_id / "state.json"
        if state_path.exists():
            with open(state_path) as f:
                return json.load(f)
        raise FileNotFoundError(f"State file for experiment {experiment_id} not found.")

    def _save_state(self, experiment_id: str, state: dict):
        state_path = self.experiments_dir / experiment_id / "state.json"
        with open(state_path, "w") as f:
            json.dump(state, f, indent=2)

    def start_experiment(self, intention: str, experiment_type: str) -> str:
        # Stash current if exists
        current_id = self._get_current_experiment_id()
        if current_id:
            self.stash_incomplete(current_id)

        # Create new experiment
        timestamp = datetime.datetime.now().strftime(self.config.get("date_format", "%Y%m%d_%H%M%S"))
        experiment_id = f"{timestamp}_{experiment_type}"
        experiment_dir = self.experiments_dir / experiment_id

        experiment_dir.mkdir(parents=True, exist_ok=True)
        (experiment_dir / ".metadata").mkdir(exist_ok=True)
        (experiment_dir / "artifacts").mkdir(exist_ok=True)
        (experiment_dir / "assessments").mkdir(exist_ok=True)

        state = {
            "id": experiment_id,
            "timestamp": datetime.datetime.now().isoformat(),
            "type": experiment_type,
            "intention": intention,
            "status": "ACTIVE",
            "artifacts": [],
            "assessments": [],
            "open_questions": [],
            "roadmap": [],
        }

        self._save_state(experiment_id, state)
        self._set_current_experiment_id(experiment_id)

        print(f"Started experiment: {experiment_id}")
        return experiment_id

    def stash_incomplete(self, experiment_id: str) -> bool:
        try:
            state = self._load_state(experiment_id)
            if state["status"] == "ACTIVE":
                state["status"] = "INCOMPLETE"
                self._save_state(experiment_id, state)
                print(f"Stashed incomplete experiment: {experiment_id}")
            self._clear_current_experiment_id()
            return True
        except Exception as e:
            print(f"Error stashing experiment {experiment_id}: {e}")
            return False

    def record_artifact(self, artifact_path: str, metadata: dict = None, experiment_id: str = None) -> bool:
        if experiment_id is None:
            experiment_id = self._get_current_experiment_id()
            if not experiment_id:
                print("No active experiment found.")
                return False

        try:
            state = self._load_state(experiment_id)

            # Copy artifact to experiment folder
            src_path = Path(artifact_path)
            if not src_path.exists():
                print(f"Artifact not found: {src_path}")
                return False

            dest_dir = self.experiments_dir / experiment_id / "artifacts"
            dest_path = dest_dir / src_path.name
            shutil.copy2(src_path, dest_path)

            artifact_record = {
                "path": f"artifacts/{src_path.name}",
                "type": metadata.get("type", "unknown") if metadata else "unknown",
                "timestamp": datetime.datetime.now().isoformat(),
                "metadata": metadata or {},
            }

            state["artifacts"].append(artifact_record)
            self._save_state(experiment_id, state)
            print(f"Recorded artifact: {src_path.name} to {experiment_id}")
            return True
        except Exception as e:
            print(f"Error recording artifact: {e}")
            return False

    def get_context(self, experiment_id: str = None) -> dict:
        if experiment_id is None:
            experiment_id = self._get_current_experiment_id()

        if not experiment_id:
            return {}

        return self._load_state(experiment_id)

    def provide_feedback(self, feedback: str, experiment_id: str = None) -> bool:
        # This could append to a feedback log or assessment
        # For now, let's just print it, or maybe add to open_questions/roadmap if structured
        # Or create a feedback artifact
        if experiment_id is None:
            experiment_id = self._get_current_experiment_id()

        if not experiment_id:
            return False

        feedback_file = self.experiments_dir / experiment_id / "assessments" / "ai_feedback.md"
        with open(feedback_file, "a") as f:
            f.write(f"\n## Feedback {datetime.datetime.now().isoformat()}\n{feedback}\n")

        return True

    def export_experiment(self, experiment_id: str, format: str = "archive", destination: str = "./exports") -> str:
        experiment_dir = self.experiments_dir / experiment_id
        if not experiment_dir.exists():
            raise FileNotFoundError(f"Experiment {experiment_id} not found")

        dest_path = Path(destination)
        dest_path.mkdir(parents=True, exist_ok=True)

        if format == "archive":
            archive_name = dest_path / experiment_id
            shutil.make_archive(str(archive_name), "zip", experiment_dir)
            print(f"Exported experiment to {archive_name}.zip")
            return str(archive_name) + ".zip"

        return ""

    def list_experiments(self) -> list[dict]:
        experiments = []
        for d in self.experiments_dir.iterdir():
            if d.is_dir() and (d / "state.json").exists():
                try:
                    state = self._load_state(d.name)
                    experiments.append(state)
                except:
                    pass
        return sorted(experiments, key=lambda x: x["timestamp"], reverse=True)
