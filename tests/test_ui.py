import tkinter as tk
import unittest
from unittest.mock import patch

from app import App
from workspace import Row


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = App(testing=True)
        except tk.TclError as exc:
            if "display" in str(exc):
                self.skipTest("Display unavailable")
            raise
        self.addCleanup(self.app.destroy)

    @patch("app.messagebox.askyesno", return_value=True)
    def test_session(self, confirm):
        app = self.app
        base = dict(name="", url="https://a.test", username="u", password="p", note="")
        app.change("Test", [Row("A", base), Row("B", base), Row("B", base | {"password":"q"})])
        self.assertFalse(app.editable.get())
        for dark in (True, False):
            app.dark.set(dark)
            app.theme()
            for n in range(8):
                app.page(n)
                app.update()
        app.page(3)
        self.assertEqual(len(app.items), 2)
        app.dedup()
        self.assertEqual(len(app.rows), 2)
        app.page(4)
        app.tree.selection_set(next(iter(app.items)))
        app.resolve()
        self.assertEqual(len(app.rows), 1)
        app.undo()
        self.assertEqual(len(app.rows), 2)
        app.editor(app.rows[0])
        app.update()
        app.grab_current().destroy()
        app.export()
        app.update()
        app.grab_current().destroy()

    def test_language_and_theme(self):
        app = self.app
        app.geometry("1000x650")
        app.page(1)
        app.search.set("sample")
        app.box.current(2)
        app.switch(True)
        self.assertEqual(app.search.get(), "sample")
        self.assertEqual(app.box.current(), 2)
        self.assertEqual(app.title_label.cget("text"), "Compare")
        for i in range(8):
            app.page(i)
            app.update()
        self.assertTrue(all(b.winfo_ismapped() for b in app.nav))
        app.switch(False)
        self.assertEqual(app.title_label.cget("text"), "Журнал")

    def test_windows_setting(self):
        import sys
        from unittest.mock import MagicMock
        from appearance import system_dark
        registry = MagicMock()
        with patch.dict(sys.modules, {"winreg": registry}):
            for value in (0, 1):
                registry.QueryValueEx.return_value = (value, 4)
                self.assertEqual(system_dark(), not value)
            registry.OpenKey.side_effect = OSError
            self.assertTrue(system_dark())

    def test_empty_layout_then_search_and_sort(self):
        app = self.app
        app.geometry("950x590")
        app.update()
        self.assertTrue(app.empty.winfo_ismapped())
        self.assertFalse(app.table.winfo_ismapped())
        self.assertFalse(app.metrics.winfo_ismapped())
        app.page(2)
        app.editable.set(True)
        app.refresh()
        app.update()
        self.assertTrue(app.edit_box.winfo_ismapped())
        self.assertTrue(app.actions.winfo_ismapped())

        base = dict(name="", url="https://a.test", username="Demo", password="sample", note="")
        app.change("Synthetic data", [Row("A", base), Row("A", base | {"username": "Guest"})])
        app.update()
        self.assertTrue(app.table.winfo_ismapped())
        self.assertFalse(app.empty.winfo_ismapped())
        col = app.tree["columns"][1]
        app.sort(col)
        app.sort(col)
        self.assertEqual(app.tree.set(app.tree.get_children()[0], col), "Guest")
        app.search.set("no matching entry")
        app.refresh()
        app.update()
        self.assertTrue(app.empty_button.winfo_ismapped())
        app.empty_button.invoke()
        self.assertEqual(len(app.items), 2)
        self.assertFalse(app.tree.xview()[0])
        self.assertAlmostEqual(app.tree.xview()[1], 1)

    def test_import_expand_and_export(self):
        import io
        from core import DomainRule
        from workspace import read_table

        app = self.app
        inputs = [
            io.StringIO("name,url,username,password,note\nDemo,https://a.test,User,example,\n"),
            io.StringIO("url;login;password;name\nhttps://a.test;User;example;Demo\n"),
        ]
        with patch("app.filedialog.askopenfilenames", return_value=("A.csv", "B.csv")), \
                patch("app.Path.open", side_effect=inputs):
            app.load()
        self.assertEqual(len(app.files), 2)
        self.assertEqual(len(app.analysis.extra), 1)
        app.page(3)
        with patch("app.messagebox.askyesno", return_value=True):
            app.dedup()
        app.rules = [DomainRule("Example", ["https://a.test", "https://b.test"])]
        app.expand()
        dialog = app.grab_current()
        self.assertIsNotNone(dialog)
        dialog.winfo_children()[0].winfo_children()[-1].winfo_children()[0].invoke()
        self.assertEqual({row.origin for row in app.rows}, {"https://a.test", "https://b.test"})

        destination = io.StringIO()
        destination.close = lambda: None
        app.export()
        frame = app.grab_current().winfo_children()[0]
        frame.winfo_children()[1].current(2)
        with patch("app.filedialog.asksaveasfilename", return_value="result.csv"), \
                patch("app.Path.open", return_value=destination), patch("app.messagebox.showinfo"):
            frame.winfo_children()[-1].winfo_children()[0].invoke()
        destination.seek(0)
        profile, rows = read_table(destination, "Export")
        self.assertEqual(profile.delimiter, ";")
        self.assertEqual(len(rows), 2)

    def test_button_keyboard_focus_clears_on_click(self):
        app = self.app
        app.update()
        button = app.nav[1]
        button.event_generate("<<TraverseIn>>")
        self.assertTrue(button.instate(("user1",)))
        button.event_generate("<Enter>", x=10, y=12)
        button.event_generate("<ButtonPress-1>", x=10, y=12)
        button.event_generate("<ButtonRelease-1>", x=10, y=12)
        self.assertFalse(button.instate(("user1",)))
        self.assertEqual(app.index, 1)

    def test_apple_catalog_requires_confirmation_and_supports_undo(self):
        import io
        from tkinter import ttk

        app = self.app
        data = io.StringIO("url,username,password\nhttps://bsky.app/login,Demo,sample\n")
        with patch("app.filedialog.askopenfilenames", return_value=("A.csv",)), \
                patch("app.Path.open", return_value=data):
            app.load()
        self.assertEqual(len(app.apple_suggestions), 1)
        catalog_button = app.actions.winfo_children()[-1]
        catalog_button.invoke()
        dialog = app.grab_current()
        app.update()
        frame = dialog.winfo_children()[0]
        panes = frame.winfo_children()[2]
        targets = panes.winfo_children()[1].winfo_children()[0]
        self.assertIsInstance(targets, ttk.Treeview)
        preview = [targets.item(item, "values") for item in targets.get_children()]
        self.assertEqual(preview, [("https://bsky.app", "Да", "—"), ("https://bsky.social", "—", "1")])
        self.assertEqual(len(app.rows), 1)
        apply = frame.winfo_children()[-1].winfo_children()[0]
        with patch("app.messagebox.askyesno", return_value=False) as confirm:
            apply.invoke()
            confirm.assert_called_once()
        self.assertEqual(len(app.rows), 1)
        with patch("app.messagebox.askyesno", return_value=True) as confirm:
            apply.invoke()
            confirm.assert_called_once()
        self.assertEqual({row.origin for row in app.rows}, {"https://bsky.app", "https://bsky.social"})
        self.assertFalse(app.apple_suggestions)
        app.undo()
        self.assertEqual(len(app.rows), 1)
        self.assertEqual(len(app.apple_suggestions), 1)

    def test_rules_catalog_is_searchable_without_an_import(self):
        app = self.app
        app.page(6)
        app.apple_tab.invoke()
        app.update()
        self.assertEqual(len(app.items), len(app.apple_catalog.groups))
        app.search.set("bsky.social")
        app.refresh()
        self.assertEqual(len(app.items), 1)
        item = next(iter(app.items))
        app.tree.selection_set(item)
        app.open_selected()
        window = app.grab_current()
        self.assertIsNotNone(window)
        buttons = window.winfo_children()[0].winfo_children()[-1].winfo_children()
        self.assertEqual([button.cget("text") for button in buttons], ["Закрыть"])
        window.destroy()
        self.assertFalse(app.rows)
        app.local_tab.invoke()
        self.assertFalse(app.catalog_view)

    def test_filter_popup_uses_active_palette_and_keyboard_selection(self):
        app = self.app
        data = dict(name="", url="https://a.test", username="Demo", password="sample", note="")
        app.change("Synthetic data", [Row("A", data)])
        app.page(1)
        app.update()
        for dark in (True, False):
            app.dark.set(dark)
            app.theme()
            app.box.current(0)
            app.box.event_generate("<ButtonPress-1>", x=10, y=12)
            app.update()
            popup = app.tk.call("ttk::combobox::PopdownWindow", app.box)
            listbox = popup + ".f.l"
            self.assertTrue(app.tk.getboolean(app.tk.call("winfo", "ismapped", popup)))
            self.assertEqual(app.tk.call(listbox, "cget", "-background"), app.colors.surface)
            app.tk.call(listbox, "selection", "clear", 0, "end")
            app.tk.call(listbox, "selection", "set", 1)
            app.tk.call("event", "generate", listbox, "<Return>")
            app.update()
            self.assertEqual(app.box.current(), 1)
            self.assertFalse(app.tk.getboolean(app.tk.call("winfo", "ismapped", popup)))
