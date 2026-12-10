# CyberWatch

A defensive security portfolio lab built with **Python, SQLite and Tkinter**. Synthetic data shows how to generate explainable alerts, investigate evidence and record a human decision. [Português](README.md).

**Portfolio MVP.** No real monitoring, attack attribution or automatic response. The dashboard includes authentication alerts, HTTP triage and Markdown export, four replayable challenge scenarios and a separate bounded loopback demo. See the [60–90 second walkthrough](DEMO.md#triagem-http-em-60-a-90-segundos).

## Run from a terminal

Use **Python 3.12 or newer**. Running from the repository root needs no
`pip` installs or separate SQLite package. If you already downloaded the
project, open a terminal in the folder containing this README and skip the
clone step.

### Ubuntu 24.04 LTS or Debian 13

```bash
sudo apt update
sudo apt install git python3 python3-tk

git clone https://github.com/matpfre/cyberwatch-portfolio.git cyberwatch
cd cyberwatch
python3 --version
python3 -m tkinter
```

Close the Tkinter test window before continuing. If `python3 --version`
reports an older Python (for example, on Debian 12), use a separate Python
3.12+ installation with Tkinter. Do not replace your operating system's Python.

### Windows PowerShell

Install [Python 3.12+ for Windows](https://www.python.org/downloads/windows/)
with Tcl/Tk support and [Git for Windows](https://git-scm.com/install/windows).
Open a new **PowerShell** window afterward.

```powershell
git clone https://github.com/matpfre/cyberwatch-portfolio.git cyberwatch
Set-Location .\cyberwatch
py -3 --version
py -3 -m tkinter
```

Close the Tkinter test window. If `py` is not found, use `python` in the
Windows commands only after `python --version` reports 3.12 or newer.

## 90-second SOC walkthrough

From the repository root, use the block for your OS. Choose a fresh database
name to reproduce the sample; if `demo-soc.sqlite` exists, use a new name
consistently without deleting existing data.

**Ubuntu/Debian:**

```bash
python3 -m cyberwatch doctor
python3 -m cyberwatch import --db demo-soc.sqlite fixtures/auth-demo.jsonl
python3 -m cyberwatch detect --db demo-soc.sqlite
python3 -m cyberwatch alerts --db demo-soc.sqlite
python3 -m cyberwatch panel --db demo-soc.sqlite
```

**Windows PowerShell:**

```powershell
py -3 -m cyberwatch doctor
py -3 -m cyberwatch import --db demo-soc.sqlite fixtures/auth-demo.jsonl
py -3 -m cyberwatch detect --db demo-soc.sqlite
py -3 -m cyberwatch alerts --db demo-soc.sqlite
py -3 -m cyberwatch panel --db demo-soc.sqlite
```

A fresh database receives **10 events** and detection produces **1 alert**,
for `evt-004`. Re-importing does not duplicate the records. The rule looks for
at least three failures for the same account and source in the five minutes
before a success; an alert is not confirmation of compromise.

Select `evt-004`, open a P2 ticket, and move it to **Em triagem**. Open
**Ver linha do tempo** to review four authentication events and two fictional
resource accesses: one denied, one permitted. Assume the fictional user confirms
the activity, record the reason, then close as **Falso positivo**. Show the
ticket history and the SLA ratio with its denominator. This demo does not
contact a service or take any automated action.
[Full recording script in Portuguese](DEMO.md#caso-soc-do-alerta-ao-encerramento).

### Optional verification commands

Run these after importing the sample below.

**Ubuntu/Debian:**

```bash
python3 -m unittest discover -s tests -v
python3 -m cyberwatch events --db demo-soc.sqlite
python3 -m evaluation.run
```

**Windows PowerShell:**

```powershell
py -3 -m unittest discover -s tests -v
py -3 -m cyberwatch events --db demo-soc.sqlite
py -3 -m evaluation.run
```

`doctor` checks Python and SQLite without creating a database. For a
terminal-only session, skip `-m tkinter` and `cyberwatch panel`. See
[demo](DEMO.md), [planning](PLANEJAMENTO.md) and [test criteria](TESTES.md).

On the [separate synthetic sample](evaluation/README.md), precision was 2/3 (66.7%) and recall was 2/4 (50%). Alerts require human review, and these results do not estimate production performance.

## Experimental HTTP extension

See [HTTP_DEMO.md](HTTP_DEMO.md) for the offline experiment with synthetic per-minute HTTP metrics. It does not connect to the API or identify an attack.

## Interactive local HTTP lab

The **Laboratório HTTP** tab shows the response, status and latency of an in-memory loopback sales demo. It supports one request per click or a timed round capped at one request per second. The separate **Tráfego HTTP** tab remains synthetic. See [the lab guide](LABORATORIO_HTTP.md).

## HTTP report and challenge mode

Save a review in **Tráfego HTTP** to export the alert, the previous window, and your note to Markdown. In **Modo desafio**, read four fictional scenarios before revealing the answer and the detector result. See [the HTTP guide](HTTP_DEMO.md#exportar-a-triagem).

Challenge replay walks through the synthetic windows one minute at a time. Play, pause or step manually without sending requests.

## Incident queue (SOC demonstration)

Select a fictional authentication alert in **Alertas e revisão** and click
**Levar à fila**. In **Fila de incidentes**, choose a priority, enter an opening
note and select **Abrir chamado**. Demo SLA targets start at opening: P1 one
hour, P2 four hours, P3 twenty-four hours. Select **Atualizar fila** to refresh
the overdue counts. Each alert can have one manual incident. Write a note for
each change; the SQLite timeline retains triage, escalation and closure, with
no external notifications or changes to the original alert review.
