"""Exercise the comparison layout through existing Manager widgets with fixture data."""
import os
from unittest.mock import patch

import test_ui_starlight as fixture


class AstraUI(fixture.StarlightUI):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, AIM_WORKSPACE='astra'):
            super().setUpClass()

    def test_01_navigation_and_responsive_layout(self):
        a = self.a
        self.assertEqual(a.tabs.select(), str(a.astra_home))
        updates = a.song_updates
        home_buttons = (w for frame in a.astra_home.winfo_children() for w in frame.winfo_children()
                        if isinstance(w, fixture.ttk.Button))
        next(b for b in home_buttons if b.cget('text').startswith(a.tabs.tab(updates.page, 'text'))).invoke()
        self.w.geometry('1280x740')
        self.settle()
        self.assertEqual(a.tabs.select(), str(updates.page))
        panel = a.astra_inspector
        self.assertTrue(panel.panel.winfo_ismapped())
        updates.rows = [dict(title='Test song', group='Group', folder='', status='Test')]
        updates.render()
        updates.tree.focus('0')
        updates.tree.selection_set('0')
        self.settle()
        self.assertEqual(panel.title.tk.call(panel.title._w, 'cget', '-text'), 'Test song')
        self.w.geometry('900x640')
        self.settle()
        self.assertFalse(panel.panel.winfo_ismapped())
        self.assertTrue(updates.download_button.winfo_ismapped())
        self.assertEqual(updates.checked, {0})
        a.navigation[str(a.theme_page)].invoke()
        self.settle()
        self.assertEqual(a.tabs.select(), str(a.theme_page))
        a.games.buttons.winfo_children()[0].invoke()
        self.settle()
        self.assertEqual(a.tabs.select(), str(a.astra_home))
