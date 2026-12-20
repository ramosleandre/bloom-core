// Separate ordinary application used by the opt-in native foreground regression check.
import Gtk from 'gi://Gtk?version=3.0';
import GLib from 'gi://GLib';

Gtk.init(null);
const window = new Gtk.Window({
  title: 'Bloom foreground test · competing application',
  default_width: 1100,
  default_height: 760,
});
window.add(new Gtk.Label({ label: 'Synthetic application covering Bloom during generation' }));
window.connect('destroy', () => Gtk.main_quit());
window.connect('map-event', () => {
  print('MAPPED');
  return false;
});
window.show_all();
GLib.timeout_add(GLib.PRIORITY_DEFAULT, 50, () => {
  if (!window.is_active) return GLib.SOURCE_CONTINUE;
  print('FOCUSED');
  return GLib.SOURCE_REMOVE;
});
Gtk.main();
