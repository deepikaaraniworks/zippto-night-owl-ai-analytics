# Publish on GitHub and Streamlit Community Cloud

## GitHub
1. On github.com create a new **public** repository named `zippto-night-owl`, with no README.
2. In the project folder run the commands in HOW_TO_RUN.md (section "Put it on GitHub").
3. Open the repository in a private window and check that the files and PDFs are visible.

## Streamlit Community Cloud
1. Sign in at share.streamlit.io with GitHub.
2. Create app -> deploy from GitHub: repository `zippto-night-owl`, branch `main`, main file `app.py`.
3. In Advanced settings choose Python 3.12.
4. Deploy. The first load cleans the data and takes a little longer.
5. In the app's sharing settings make sure anyone can view it. Test the link in a private window.

## Ask the Data in the cloud
A cloud app cannot reach Ollama on your laptop. The deployed assistant answers the vetted questions from DuckDB with no model, which is enough for the demo.
Options for free-form questions online: (a) keep it local and show it live, (b) host Ollama on a server and set `OLLAMA_URL`, (c) switch `ollama_generate` to a hosted LLM API with the key in Streamlit secrets. Do not commit keys.

## Report link
Use the GitHub link to `reports/Zippto_Night_Owl_Report.pdf`.
