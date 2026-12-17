# RepoWatch

Finds GitHub repositories with early growth potential before they become trending.

## Explore the GitHub data

`notebooks/inspect_github_data.ipynb` fetches one repository and charts its star history, then searches for several, and shows what GitHub returns.

1. Put your GitHub token in a `.env` file in the project folder: `GITHUB_TOKEN=your_token`
2. Install everything: `uv sync`
3. Open the notebook in VS Code, choose the `.venv` Python as the kernel, and run the cells from top to bottom.

Notebooks save their output. Clear it before committing if you looked at private repositories.
