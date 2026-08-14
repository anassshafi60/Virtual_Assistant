import argparse
import logging

from jarvis.core import single_instance
from jarvis.core.config_loader import Config, load_config
from jarvis.core.logger import setup_logger
from jarvis.router import IntentRouter


def run_console(logger: logging.Logger, router: IntentRouter) -> None:
    """Run the interactive console loop: prompt, route, print the reply.

    Exits on 'exit'/'quit', on the sleep command, or on EOF/interrupt.
    """
    print("Jarvis is online. Type a command (or 'exit' to quit).")

    while True:
        text = ""
        try:
            text = input("You: ").strip()
            if not text:
                continue
            if text.lower() in {"exit", "quit"}:
                break
            result = router.route(text)
            action = result.get("action", "unknown")
            response = result.get("response", "")
            print(f"Jarvis: {response}")
            logger.info("INPUT=%r ACTION=%r RESPONSE=%r", text, action, response)
            if action == "sleep":
                break
        except (EOFError, KeyboardInterrupt):
            break
        except Exception:
            logger.exception("Error handling command: %r", text)
            print("Jarvis: Something went wrong.")

    print("Jarvis: Goodbye.")


def _get_hotkey(config: Config) -> str:
    return (config.hotkey or "ctrl+alt+j").strip()


def run_background(
    config: Config, logger: logging.Logger, router: IntentRouter
) -> None:
    """Run the tray/hotkey foreground: listeners, tray icon, event loop.

    Starts the index watcher and the single-instance show listener, then
    drives a Tk root loop that dispatches show / reindex / exit events.
    """
    import queue
    import threading
    import tkinter as tk
    from tkinter import messagebox

    from jarvis.core import hotkey as hotkey_mod
    from jarvis.core import tray as tray_mod
    from jarvis.skills import doc_search
    from jarvis.skills.doc_search import reindex

    q = queue.Queue()
    hotkey_str = _get_hotkey(config)

    watcher = None
    try:
        from jarvis.skills.index_watcher import IndexWatcher

        watcher = IndexWatcher(doc_search.index_folders(config))
        watcher.start()
    except Exception as exc:
        logger.warning("Index watcher could not be started: %r", exc)

    def on_show():
        q.put("show")

    def on_reindex():
        q.put("reindex")

    def on_exit():
        q.put("exit")

    single_instance.start_show_listener(on_show)
    logger.info(
        "Jarvis 'show' listener active on 127.0.0.1:%d.",
        single_instance.SHOW_PORT,
    )

    tray = tray_mod.JarvisTray(on_show, on_reindex, on_exit)
    tray.run_detached()
    logger.info("Jarvis background started. Tray icon shown, hotkey: %r.", hotkey_str)

    root = tk.Tk()
    root.withdraw()
    root.title("Jarvis")

    hotkey_ok = hotkey_mod.register_global_hotkey(hotkey_str, on_show)
    if not hotkey_ok:
        logger.warning("Global hotkey %r could not be registered.", hotkey_str)

    def handle_show():
        logger.info("Show orb requested.")
        if hotkey_mod.orb_available():
            hotkey_mod.show_orb_popup(router, on_close_request=lambda: q.put("exit"))
        else:
            hotkey_mod.open_input_box(root, router)

    def do_reindex():
        try:
            result = reindex(config)
        except Exception as exc:
            result = f"Reindex failed: {exc}"
        q.put(("REINDEX_DONE", result))

    while True:
        try:
            item = q.get(timeout=0.15)
        except queue.Empty:
            item = None
        if item is not None:
            if item == "show":
                handle_show()
            elif item == "reindex":
                logger.info("Reindex requested from tray.")
                threading.Thread(target=do_reindex, daemon=True).start()
            elif isinstance(item, tuple) and item[0] == "REINDEX_DONE":
                messagebox.showinfo("Jarvis - Reindex", item[1], parent=root)
            elif item == "exit":
                if watcher is not None:
                    watcher.stop()
                tray.stop()
                hotkey_mod.unregister_global_hotkey(hotkey_str)
                logger.info("Jarvis background exiting via tray.")
                break
        root.update()

    logger.info("Jarvis background loop finished.")


def main() -> None:
    """Entry point: parse args, guard single instance, and run the chosen mode.

    Console mode (default) drives the read-eval-print loop; --background
    runs the tray + global hotkey experience.
    """
    parser = argparse.ArgumentParser(
        prog="jarvis", description="Jarvis personal assistant"
    )
    parser.add_argument(
        "--background",
        action="store_true",
        help="Run in the background with a tray icon and global hotkey "
        "instead of the console loop.",
    )
    args = parser.parse_args()

    if not single_instance.acquire_mutex():
        message = single_instance.notify_running_instance()
        setup_logger().info("Duplicate instance refused: %s", message)
        if not args.background:
            print(message)
        return

    config = load_config()
    logger = setup_logger()
    router = IntentRouter(config)

    if args.background:
        run_background(config, logger, router)
    else:
        run_console(logger, router)


if __name__ == "__main__":
    main()