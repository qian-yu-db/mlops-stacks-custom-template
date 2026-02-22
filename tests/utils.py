import os
import pathlib
import pytest
import json
import subprocess
from functools import wraps

RESOURCE_TEMPLATE_ROOT_DIRECTORY = str(pathlib.Path(__file__).parent.parent)

AZURE_DEFAULT_PARAMS = {
    "input_setup_cicd_and_project": "CICD_and_Project",
    "input_root_dir": "my-mlops-project",
    "input_project_name": "my-mlops-project",
    "input_cloud": "azure",
    "input_cicd_platform": "github_actions",
    "input_databricks_staging_workspace_host": "https://adb-4122761581238891.11.azuredatabricks.net",
    "input_databricks_prod_workspace_host": "https://adb-3561884492147148.8.azuredatabricks.net",
    "input_default_branch": "main",
    "input_release_branch": "feature",
    "input_read_user_group": "users",
    "input_include_feature_store": "yes",
    "input_include_mlflow_recipes": "no",
    "input_include_models_in_unity_catalog": "yes",
    "input_schema_name": "edsvoya_operations",
    "input_unity_catalog_read_user_group": "account users",
    "input_staging_catalog_name": "edsvoya_p_stg",
    "input_prod_catalog_name": "edsvoya_prod",
    "input_test_catalog_name": "edsvoya_p_stg",
    "input_docker_image": "databricksfieldeng/mlopsstacks:latest",
}


def parametrize_by_project_generation_params(fn):
    """Simplified parametrize: Azure-only, UC+FeatureStore always on, no recipes."""
    @pytest.mark.parametrize(
        "cloud,cicd_platform,setup_cicd_and_project,include_feature_store,include_mlflow_recipes,include_models_in_unity_catalog",
        [
            ("azure", "github_actions", "CICD_and_Project", "yes", "no", "yes"),
        ],
    )
    @wraps(fn)
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)

    return wrapper


@pytest.fixture
def generated_project_dir(
    tmpdir,
    databricks_cli,
    cloud,
    cicd_platform,
    setup_cicd_and_project,
    include_feature_store,
    include_mlflow_recipes,
    include_models_in_unity_catalog,
):
    params = {
        "input_setup_cicd_and_project": setup_cicd_and_project,
        "input_root_dir": "my-mlops-project",
        "input_cloud": cloud,
        "input_cicd_platform": cicd_platform,
        "input_databricks_staging_workspace_host": "https://adb-4122761581238891.11.azuredatabricks.net",
        "input_databricks_prod_workspace_host": "https://adb-3561884492147148.8.azuredatabricks.net",
        "input_default_branch": "main",
        "input_release_branch": "feature",
        "input_project_name": "my-mlops-project",
        "input_include_feature_store": include_feature_store,
        "input_include_mlflow_recipes": include_mlflow_recipes,
        "input_read_user_group": "users",
        "input_include_models_in_unity_catalog": include_models_in_unity_catalog,
        "input_schema_name": "edsvoya_operations",
        "input_unity_catalog_read_user_group": "account users",
        "input_inference_table_name": "edsvoya_p_stg.my_mlops_project.predictions",
        "input_staging_catalog_name": "edsvoya_p_stg",
        "input_prod_catalog_name": "edsvoya_prod",
        "input_test_catalog_name": "edsvoya_p_stg",
        "input_docker_image": "databricksfieldeng/mlopsstacks:latest",
    }
    generate(tmpdir, databricks_cli, params)
    return tmpdir


def read_workflow(tmpdir):
    return (tmpdir / "my-mlops-project" / ".github/workflows/run-tests.yml").read_text(
        "utf-8"
    )


def markdown_checker_configs(tmpdir):
    markdown_checker_config_dict = {
        "ignorePatterns": [
            {"pattern": "http://127.0.0.1:5000"},
            {"pattern": "https://adb-4122761581238891.11.azuredatabricks.net*"},
            {"pattern": "https://adb-3561884492147148.8.azuredatabricks.net*"},
        ],
        "httpHeaders": [
            {
                "urls": ["https://docs.github.com/"],
                "headers": {"Accept-Encoding": "zstd, br, gzip, deflate"},
            },
        ],
    }

    file_name = "checker-config.json"

    with open(tmpdir / "my-mlops-project" / file_name, "w") as outfile:
        json.dump(markdown_checker_config_dict, outfile)


def generate(directory, databricks_cli, context):
    params = {
        **AZURE_DEFAULT_PARAMS,
        **context,
    }
    json_string = json.dumps(params)
    config_file = directory / "config.json"
    config_file.write(json_string)
    subprocess.run(
        f"echo dapi123 | {databricks_cli} configure --host https://123",
        shell=True,
        check=True,
    )
    subprocess.run(
        f"{databricks_cli} bundle init {RESOURCE_TEMPLATE_ROOT_DIRECTORY} --config-file {config_file} --output-dir {directory}",
        shell=True,
        check=True,
    )


@pytest.fixture(scope="session")
def databricks_cli(tmp_path_factory):
    # create tools dir
    tool_dir = tmp_path_factory.mktemp("tools")
    # copy script and make it executable
    install_script_path = os.path.join(os.path.dirname(__file__), "install.sh")
    # download databricks cli
    databricks_cli_dir = tool_dir / "databricks_cli"
    databricks_cli_dir.mkdir()
    subprocess.run(
        ["bash", install_script_path, databricks_cli_dir],
        capture_output=True,
        text=True,
    )

    yield f"{databricks_cli_dir}/databricks"
    # no need to remove the files as they are in test temp dir


def paths(directory):
    paths = list(pathlib.Path(directory).glob("**/*"))
    paths = [r.relative_to(directory) for r in paths]
    return {str(f) for f in paths if str(f) != "."}
