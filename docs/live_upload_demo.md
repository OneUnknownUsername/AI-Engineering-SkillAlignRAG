# Running the Dashboard with Live Uploads

How to open the full dashboard on the university GPU, upload a course file and watch the results update. To only view saved results, use the read-only dashboard on a laptop instead (see the [README](../README.md#dashboard-phases-a-and-b)).

The dashboard runs inside a JupyterLab notebook. It opens no port and uses no tunnel, proxy or external service.

## Before the first time

In a JupyterLab terminal on the cluster, in the project folder:

1. **Get the code:** `git pull`
2. **Check for the dashboard pages:** `ls dashboard/dist`. If the folder is missing, run `npm ci && npm run build` in `dashboard/`, or upload the built `dist` folder with the Open OnDemand file manager.
3. **Create an account that can upload:**

   ```bash
   .venv/bin/python -m src.dashboard.accounts add YOUR_NAME --role approved_staff
   ```

   It asks for a password twice and shows nothing while you type. To set a new password later, run `.venv/bin/python -m src.dashboard.accounts password YOUR_NAME`.

The course files, saved results and models must already be on the cluster. They are not in this repository. The first cell of the notebook checks for them.

## Each session

1. In Open OnDemand, start **JupyterLab** with a GPU (`2g.45gb`).
2. Open [`notebooks/dashboard.ipynb`](../notebooks/dashboard.ipynb) with the **Python 3 (ipykernel)** kernel and run the first cell.
3. If it says the session is now set up, save the notebook, reload the browser page, choose the **SkillAlign Dashboard** kernel at the top right, and run the cell again. Every line should say `OK`.
4. Run the dashboard cell. The first run copies about 170 MB of files, which can take a few minutes.
5. Click **Open in a new browser tab** and sign in. Keep the notebook tab open behind it.

## Uploading a file

1. Click **Upload**, then choose the course, the category and the file (PDF, PPTX or DOCX, up to 100 MB).
2. Tick the confirmation box and click **Submit**.
3. The affected cells change from **Pending** to **Processing**, then to the new result. Click a result to see its quote, file and page.

Uploads change only `outputs/dashboard/notebook_workspace`, never the course files or the evaluated results. To discard them and start again, run this in a cell and use the dashboard that appears under it:

```python
notebook_dashboard.open_dashboard(HF_HOME, reset=True)
```

## How long it takes

| Part | Depends on file length? | Notes |
| :--- | :--- | :--- |
| Loading the models | No | Once, when the dashboard opens. They then stay loaded for every upload |
| Reading the file | **Yes** | Quick for normal text; slow for scanned pages and large pictures, which need text recognition |
| Updating the search index | Slightly | Only new or changed pages are processed |
| Judging the 12 skills | No | About 6 s on the B200. The language model reads only the 3 best-matching pages for each skill |

Full uploads of the 4-slide demo file on the B200 (2027-01-01, one run each):

| Upload | Time |
| :--- | ---: |
| Loading everything each time (before the change) | 82 s |
| Models kept loaded, first upload after opening | 32 s |
| Models kept loaded, second upload of the same file | 12 s |

The first upload is slower because it waits for any model still loading, and because the search model loads when it is first used. The second upload also reused the search data of the unchanged pages, so a new file can take slightly longer.

Measured on a laptop on 2027-01-01, for reading and indexing only:

| File | Loading everything each time | Models kept loaded |
| :--- | ---: | ---: |
| 4 text slides | 2.7 s | 1.2 s |
| 55 text slides | 9.9 s | 2.6 s |
| 12 scanned slides | 30.1 s | 22.5 s |

Both ways gave the same page text and search vectors. Scanned slides took about 2 s each, so a long scanned file can take minutes. Use a PDF with selectable text for a live demonstration.

## Before a presentation

- Start the session early, because the GPU queue and the first model load take time.
- Rehearse with the file you will present, and note which results change.
- Reset the dashboard (above), so that those results can change again. This also loads the models again, so the next upload is a slow first one.
- After the reset, do one warm-up upload, so that the live one is fast. Use a file that a different course already has, in the same category, so that the results you will present are not affected.
- Use the exact file you rehearsed with. A new file changes a result only if it is among the 3 best matches for a skill and its quote passes the checks. [`demo/Demo_Model_Deployment_Slides.pdf`](demo/Demo_Model_Deployment_Slides.pdf) is a made-up deck for SAIA2113, Lecture slides (Taught), written for skills S11 and S12.
- Do not run other cells while using the dashboard. It waits until they finish.
- Keep a screen recording of a successful upload as a backup.

Afterwards, choose **Kernel → Shut Down Kernel** and end the session in Open OnDemand. This frees the GPU.

## If something goes wrong

| What you see | What to do |
| :--- | :--- |
| `VBox(children=(Textarea…` instead of the dashboard | The page cannot show widgets yet. Save, reload the page, then run both cells again |
| **SkillAlign Dashboard** is not in the kernel list | Run the first cell on the Python 3 kernel, wait 10 seconds and reload the page |
| "The dashboard did not respond in time" | Wait until no cell shows `[*]`, then try again. If it continues, run the dashboard cell again |
| The separate tab is blank after a refresh | Close it and click **Open in a new browser tab** again |
| `PROBLEM  Downloaded models` | Set `HF_HOME` in the first cell to the folder that contains `hub/models--Qwen--Qwen2.5-14B-Instruct` |
| `PROBLEM  GPU` | Shut down other notebooks that use the GPU, or start a session with a GPU |
| Wrong username or password | Run `.venv/bin/python -m src.dashboard.accounts list`, then set a new password (above) |
| An upload shows **Update failed** | Click **Upload** to read the reason, or see the newest file in `outputs/dashboard/notebook_workspace/logs/` |
| Uploads are slow again | See `outputs/dashboard/warm_stages.log`. If the models could not be kept loaded, each upload loads them itself |

If the dashboard cannot be opened at all, [`notebooks/upload_demo.ipynb`](../notebooks/upload_demo.ipynb) is a simpler fallback. It has an Upload button and a before-and-after table, needs no account, and loads the models again for each upload.

## How it works

The notebook shows the built dashboard in a frame. Its requests are sent as JupyterLab widget messages to [`notebook_dashboard.py`](../src/dashboard/notebook_dashboard.py), which passes them through a pipe to the normal backend ([`pipe_backend.py`](../src/dashboard/pipe_backend.py)). Sign-in, roles and upload checks are the same as in the normal dashboard. [`warm_stages.py`](../src/dashboard/warm_stages.py) keeps the models loaded between uploads and runs the same reading, indexing and audit code.
