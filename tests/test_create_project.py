import os
import pathlib
import pytest
import subprocess
from utils import (
    read_workflow,
    generate,
    databricks_cli,
    markdown_checker_configs,
    paths,
    generated_project_dir,
    parametrize_by_project_generation_params,
)
from unittest import mock

DEFAULT_PROJECT_NAME = "my-mlops-project"
DEFAULT_PROJECT_DIRECTORY = "my_mlops_project"
# UUID that when set as project name, prevents the removal of files needed in testing
TEST_PROJECT_NAME = "27896cf3-bb3e-476e-8129-96df0406d5c7"
TEST_PROJECT_DIRECTORY = "27896cf3_bb3e_476e_8129_96df0406d5c7"
DEFAULT_PARAM_VALUES = {
    "input_default_branch": "main",
    "input_release_branch": "feature",
    "input_read_user_group": "users",
    "input_include_feature_store": "yes",
    "input_include_mlflow_recipes": "no",
    "input_include_models_in_unity_catalog": "yes",
    "input_schema_name": "edsvoya_operations",
    "input_unity_catalog_read_user_group": "account users",
}
DEFAULT_PARAMS_AZURE = {
    "input_cloud": "azure",
    "input_databricks_staging_workspace_host": "https://adb-4122761581238891.11.azuredatabricks.net",
    "input_databricks_prod_workspace_host": "https://adb-3561884492147148.8.azuredatabricks.net",
}


def assert_no_disallowed_strings_in_files(
    file_paths, disallowed_strings, exclude_path_matches=None
):
    """
    Assert that all files in file_paths, besides those with paths containing
    one of exclude_path_matches as a substring, do not contain any of the specified disallowed strings

    :param file_paths List of paths of files to check
    :param disallowed_strings: List of disallowed strings
    :param exclude_path_matches: List of substrings e.g. [".github", ".png"]. Any files whose paths
    contain one of these substrings will not be checked for disallowed strings
    """
    if exclude_path_matches is None:
        exclude_path_matches = []
    # Exclude binary files like pngs from being string-matched
    exclude_path_matches = exclude_path_matches + [".png", ".parquet", ".tar.gz"]
    for path in file_paths:
        assert os.path.exists(path), "Provided nonexistent path to test: %s" % path

    def assert_no_disallowed_strings(filepath):
        with open(filepath, "r") as f:
            data = f.read()
        for s in disallowed_strings:
            assert s not in data

    def should_check_file_for_disallowed_strings(path):
        return not any(
            substring in path for substring in exclude_path_matches
        ) and os.path.isfile(path)

    test_paths = list(filter(should_check_file_for_disallowed_strings, file_paths))
    for path in test_paths:
        assert_no_disallowed_strings(path)


@parametrize_by_project_generation_params
def test_no_template_strings_after_param_substitution(
    cloud, include_models_in_unity_catalog, generated_project_dir
):
    assert_no_disallowed_strings_in_files(
        file_paths=[
            os.path.join(generated_project_dir, path)
            for path in paths(generated_project_dir)
        ],
        disallowed_strings=["{{", "{%", "%}"],
        exclude_path_matches=[".github", ".yml", ".yaml"],
    )


def test_no_databricks_workspace_urls():
    # Test that there are no accidental hardcoded Databricks workspace URLs included in source files
    template_dir = pathlib.Path(__file__).parent.parent / "template"
    test_paths = [os.path.join(template_dir, path) for path in paths(template_dir)]
    assert_no_disallowed_strings_in_files(
        file_paths=test_paths,
        disallowed_strings=[
            "cloud.databricks.com",
            "gcp.databricks.com",
        ],
    )


def test_no_databricks_doc_strings_before_project_generation():
    template_dir = pathlib.Path(__file__).parent.parent / "template"
    test_paths = [os.path.join(template_dir, path) for path in paths(template_dir)]
    assert_no_disallowed_strings_in_files(
        file_paths=test_paths,
        disallowed_strings=[
            "https://learn.microsoft.com/en-us/azure/databricks",
            "https://docs.databricks.com/",
            "https://docs.gcp.databricks.com/",
        ],
    )


@pytest.mark.large
@parametrize_by_project_generation_params
def test_markdown_links(cloud, include_models_in_unity_catalog, generated_project_dir):
    markdown_checker_configs(generated_project_dir)
    subprocess.run(
        """
        npm install -g markdown-link-check@3.10.3
        find . -name \\*.md -print0 | xargs -0 -n1 markdown-link-check -c ./checker-config.json
        """,
        shell=True,
        check=True,
        executable="/bin/bash",
        cwd=(generated_project_dir / "my-mlops-project"),
    )


@pytest.mark.parametrize(
    "invalid_params",
    [
        {"input_databricks_staging_workspace_host": "http://no-https"},
        {"input_databricks_prod_workspace_host": "no-https"},
        {"input_project_name": "a"},
        {"input_project_name": "a-"},
        {"input_project_name": "Name with spaces"},
        {"input_project_name": "name/with/slashes"},
        {"input_project_name": "name\\with\\backslashes"},
        {"input_project_name": "name.with.periods"},
    ],
)
def test_generate_fails_with_invalid_params(tmpdir, databricks_cli, invalid_params):
    with pytest.raises(Exception):
        generate(tmpdir, databricks_cli, invalid_params)


@pytest.mark.parametrize("valid_params", [{}])
def test_generate_succeeds_with_valid_params(tmpdir, databricks_cli, valid_params):
    generate(tmpdir, databricks_cli, valid_params)


@parametrize_by_project_generation_params
def test_generate_project_with_default_values(
    tmpdir,
    databricks_cli,
    cloud,
    cicd_platform,
    setup_cicd_and_project,
    include_feature_store,
    include_mlflow_recipes,
    include_models_in_unity_catalog,
):
    """
    Asserts the default parameter values. The project name and experiment
    parent directory are excluded from this test as they covered in other tests. If this test fails
    due to an update of the default values, please do the following checks:
    - The default param value constants in this test are up to date.
    - The default param values in the substitution logic in the pre_gen_project.py hook are up to date.
    - The default param values in the help strings in databricks_template_schema.json are up to date.
    """
    context = {
        "input_project_name": TEST_PROJECT_NAME,
        "input_root_dir": TEST_PROJECT_NAME,
        "input_cloud": cloud,
        "input_cicd_platform": cicd_platform,
    }
    generate(tmpdir, databricks_cli, context=context)
    test_file_contents = (
        tmpdir / TEST_PROJECT_NAME / "_params_testing_only.txt"
    ).read_text("utf-8")
    params = {**DEFAULT_PARAM_VALUES, **DEFAULT_PARAMS_AZURE}
    for param, value in params.items():
        assert f"{param}={value}" in test_file_contents


def prepareContext(
    cloud,
    cicd_platform,
    setup_cicd_and_project,
    include_feature_store,
    include_mlflow_recipes,
    include_models_in_unity_catalog,
):
    context = {
        "input_setup_cicd_and_project": setup_cicd_and_project,
        "input_project_name": TEST_PROJECT_NAME,
        "input_root_dir": TEST_PROJECT_NAME,
        "input_cloud": cloud,
        "input_cicd_platform": cicd_platform,
    }
    if include_feature_store != "":
        context["input_include_feature_store"] = include_feature_store
    if include_mlflow_recipes != "":
        context["input_include_mlflow_recipes"] = include_mlflow_recipes
    if include_models_in_unity_catalog != "":
        context["input_include_models_in_unity_catalog"] = (
            include_models_in_unity_catalog
        )
    return context


@parametrize_by_project_generation_params
def test_generate_project_check_feature_store_output(
    tmpdir,
    databricks_cli,
    cloud,
    cicd_platform,
    setup_cicd_and_project,
    include_feature_store,
    include_mlflow_recipes,
    include_models_in_unity_catalog,
):
    """
    Asserts that Feature Store artifacts are always included (hardcoded in this custom template).
    """
    context = prepareContext(
        cloud,
        cicd_platform,
        setup_cicd_and_project,
        include_feature_store,
        include_mlflow_recipes,
        include_models_in_unity_catalog,
    )
    generate(tmpdir, databricks_cli, context=context)
    fs_notebook_path = (
        tmpdir
        / TEST_PROJECT_NAME
        / TEST_PROJECT_DIRECTORY
        / "feature_engineering"
        / "notebooks"
        / "GenerateAndWriteFeatures.py"
    )
    # Feature Store is always included
    assert os.path.isfile(fs_notebook_path)


@parametrize_by_project_generation_params
def test_generate_project_no_recipe_output(
    tmpdir,
    databricks_cli,
    cloud,
    cicd_platform,
    setup_cicd_and_project,
    include_feature_store,
    include_mlflow_recipes,
    include_models_in_unity_catalog,
):
    """
    Asserts that MLflow Recipes files are never included (hardcoded out in this custom template).
    """
    context = prepareContext(
        cloud,
        cicd_platform,
        setup_cicd_and_project,
        include_feature_store,
        include_mlflow_recipes,
        include_models_in_unity_catalog,
    )
    generate(tmpdir, databricks_cli, context=context)
    recipe_notebook_path = (
        tmpdir
        / TEST_PROJECT_NAME
        / TEST_PROJECT_DIRECTORY
        / "training"
        / "notebooks"
        / "TrainWithMLflowRecipes.py"
    )
    # MLflow Recipes is never included
    assert not os.path.isfile(recipe_notebook_path)


@parametrize_by_project_generation_params
def test_generate_project_no_cicd_dirs(
    tmpdir,
    databricks_cli,
    cloud,
    cicd_platform,
    setup_cicd_and_project,
    include_feature_store,
    include_mlflow_recipes,
    include_models_in_unity_catalog,
):
    """
    Ensures no CI/CD directories are present in the generated project.
    """
    context = prepareContext(
        cloud,
        cicd_platform,
        setup_cicd_and_project,
        include_feature_store,
        include_mlflow_recipes,
        include_models_in_unity_catalog,
    )
    generate(tmpdir, databricks_cli, context=context)
    project_dir = tmpdir / TEST_PROJECT_NAME
    # No CI/CD directories should be generated
    assert not os.path.isdir(project_dir / ".github")
    assert not os.path.isdir(project_dir / ".azure")
    assert not os.path.isdir(project_dir / ".gitlab")


@parametrize_by_project_generation_params
def test_generated_project_targets(
    tmpdir,
    databricks_cli,
    cloud,
    cicd_platform,
    setup_cicd_and_project,
    include_feature_store,
    include_mlflow_recipes,
    include_models_in_unity_catalog,
):
    """
    Asserts the generated databricks.yml contains only staging and prod targets.
    """
    context = prepareContext(
        cloud,
        cicd_platform,
        setup_cicd_and_project,
        include_feature_store,
        include_mlflow_recipes,
        include_models_in_unity_catalog,
    )
    generate(tmpdir, databricks_cli, context=context)
    databricks_yml = (
        tmpdir
        / TEST_PROJECT_NAME
        / TEST_PROJECT_DIRECTORY
        / "databricks.yml"
    ).read_text("utf-8")
    assert "staging:" in databricks_yml
    assert "prod:" in databricks_yml
    assert "dev:" not in databricks_yml
    assert "test:" not in databricks_yml
    # Check hardcoded catalog names
    assert "edsvoya_p_stg" in databricks_yml
    assert "edsvoya_prod" in databricks_yml


@pytest.mark.parametrize(
    "workspace_url_suffix",
    [
        "/?o=123456789#job/1234/run/9234",
        "/?o=123456789#",
        "/?o=123456789#ml/dashboard",
        "#ml/dashboard",
    ],
)
def test_workspace_dir_strip_query_params(
    tmpdir, databricks_cli, workspace_url_suffix
):
    workspace_host = "https://adb-mycoolworkspace.11.azuredatabricks.net"
    workspace_url = f"{workspace_host}{workspace_url_suffix}"
    context = {
        "input_project_name": TEST_PROJECT_NAME,
        "input_root_dir": TEST_PROJECT_NAME,
        "input_databricks_staging_workspace_host": workspace_url,
        "input_databricks_prod_workspace_host": workspace_url,
    }
    generate(tmpdir, databricks_cli, context=context)
    test_file_contents = (
        tmpdir / TEST_PROJECT_NAME / "_params_testing_only.txt"
    ).read_text("utf-8")
    assert (
        f"\ndatabricks_staging_workspace_host={workspace_host}\n" in test_file_contents
    )
    assert f"\ndatabricks_prod_workspace_host={workspace_host}\n" in test_file_contents


def test_generate_project_default_project_name_params(tmpdir, databricks_cli):
    # Asserts default parameter values for parameters that involve the project name
    generate(tmpdir, databricks_cli, context={})
    readme_contents = (tmpdir / DEFAULT_PROJECT_NAME / "README.md").read_text("utf-8")
    assert DEFAULT_PROJECT_NAME in readme_contents
