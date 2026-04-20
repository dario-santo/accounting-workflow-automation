import tkinter as tk
from automation import (
    open_portal_session,
    download_transaction_report,
    download_received_documents,
    download_issued_documents,
)

browser_instance = None


def start_session() -> None:
    global browser_instance
    if browser_instance is None:
        browser_instance = open_portal_session()


def run_transaction_report() -> None:
    if browser_instance is not None:
        download_transaction_report(browser_instance)


def run_received_documents() -> None:
    if browser_instance is not None:
        download_received_documents(browser_instance)


def run_issued_documents() -> None:
    if browser_instance is not None:
        download_issued_documents(browser_instance)


root = tk.Tk()
root.title("Accounting Automation Tool")
root.geometry("420x260")

mainframe = tk.Frame(root, bg="white")
mainframe.pack(fill="both", expand=True, padx=12, pady=12)

tk.Button(mainframe, text="Start Session", command=start_session).pack(fill="x", padx=5, pady=6)
tk.Button(mainframe, text="Download Transaction Report", command=run_transaction_report).pack(fill="x", padx=5, pady=6)
tk.Button(mainframe, text="Download Received Documents", command=run_received_documents).pack(fill="x", padx=5, pady=6)
tk.Button(mainframe, text="Download Issued Documents", command=run_issued_documents).pack(fill="x", padx=5, pady=6)

root.update_idletasks()
root.mainloop()