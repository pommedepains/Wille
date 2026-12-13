package app.wille.launcher;

import android.animation.Animator;
import android.animation.AnimatorListenerAdapter;
import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Insets;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;

import app.wille.launcher.logic.AppIndex;
import app.wille.launcher.logic.Choice;
import app.wille.launcher.logic.Defaults;
import app.wille.launcher.logic.Dtg;
import app.wille.launcher.logic.Entry;
import app.wille.launcher.logic.KeyList;
import app.wille.launcher.logic.Precedence;

/**
 * Wille Home: the home screen of the phone. It holds the home view, the list of applications, the
 * curtain between them and the option card, and keeps the clock, the battery and the list of
 * installed applications up to date.
 */
public final class HomeActivity extends Activity {
    private Store store;
    private Icons icons;
    private HomeView home;
    private DrawerView drawer;
    private CurtainView curtain;
    private SheetView sheet;

    private List<Entry> apps = new ArrayList<>();
    private Map<String, Entry> byKey = new HashMap<>();
    private boolean drawerOpen, busy, started, packagesChanged;
    private int generation;
    private int battery = -1;
    private boolean charging;

    private final BroadcastReceiver clockReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            if (Intent.ACTION_BATTERY_CHANGED.equals(intent.getAction())) readBattery(intent);
            refreshStatus();
        }
    };

    private final BroadcastReceiver packageReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            packagesChanged = true;
            if (started) reload();
        }
    };

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        store = new Store(this);
        icons = new Icons(this, Style.dp(this, 28));
        getWindow().setDecorFitsSystemWindows(false);
        getWindow().setNavigationBarContrastEnforced(false);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Style.PAPER);
        home = new HomeView(this);
        drawer = new DrawerView(this);
        drawer.setVisibility(View.GONE);
        curtain = new CurtainView(this);
        curtain.setVisibility(View.GONE);
        sheet = new SheetView(this);
        ViewGroup.LayoutParams fill = new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        root.addView(home, fill);
        root.addView(drawer, fill);
        root.addView(curtain, fill);
        root.addView(sheet, fill);
        setContentView(root);

        root.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @Override public WindowInsets onApplyWindowInsets(View v, WindowInsets insets) {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                Insets ime = insets.getInsets(WindowInsets.Type.ime());
                int bottom = Math.max(bars.bottom, ime.bottom);
                home.setInsets(bars.left, bars.top, bars.right, bars.bottom);
                drawer.setInsets(bars.left, bars.top, bars.right, bottom);
                curtain.setInsets(bars.top, bars.bottom);
                sheet.setInsets(bottom);
                return WindowInsets.CONSUMED;
            }
        });

        home.setListener(new HomeView.Listener() {
            @Override public void onOpenDrawer() { openDrawer(); }
            @Override public void onOpen(Entry entry) { Apps.launch(HomeActivity.this, entry); }
            @Override public void onOptions(Entry entry) { optionsFromHome(entry); }
            @Override public void onSettings() { showSettings(true); }
        });
        drawer.setListener(new DrawerView.Listener() {
            @Override public void onOpen(Entry entry) { Apps.launch(HomeActivity.this, entry); }
            @Override public void onOptions(Entry entry) { optionsFromDrawer(entry); }
            @Override public void onClose() { closeDrawer(); }
        });
        sheet.setReduced(store.reduced());

        // Installed, removed or updated applications arrive while the screen is not in front too.
        IntentFilter packages = new IntentFilter();
        packages.addAction(Intent.ACTION_PACKAGE_ADDED);
        packages.addAction(Intent.ACTION_PACKAGE_REMOVED);
        packages.addAction(Intent.ACTION_PACKAGE_CHANGED);
        packages.addDataScheme("package");
        registerReceiver(packageReceiver, packages);
        packagesChanged = true;
    }

    @Override protected void onStart() {
        super.onStart();
        started = true;
        // The minute tick is only listened to while the home screen can be seen.
        IntentFilter clockFilter = new IntentFilter();
        clockFilter.addAction(Intent.ACTION_TIME_TICK);
        clockFilter.addAction(Intent.ACTION_TIME_CHANGED);
        clockFilter.addAction(Intent.ACTION_TIMEZONE_CHANGED);
        clockFilter.addAction(Intent.ACTION_BATTERY_CHANGED);
        Intent sticky = registerReceiver(clockReceiver, clockFilter);
        if (sticky != null) readBattery(sticky);
        sheet.setReduced(store.reduced());
        refreshStatus();
        if (packagesChanged) reload();
    }

    @Override protected void onStop() {
        started = false;
        unregisterReceiver(clockReceiver);
        super.onStop();
    }

    @Override protected void onDestroy() {
        generation++;
        unregisterReceiver(packageReceiver);
        super.onDestroy();
    }

    /** The home button again: close what is open and stay on the home screen. */
    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent != null && Intent.ACTION_MAIN.equals(intent.getAction()) && intent.hasCategory(Intent.CATEGORY_HOME)) {
            sheet.dismissNow();
            if (drawerOpen) closeDrawer();
        }
    }

    /** A launcher never finishes: back closes the card, then the list, and otherwise does nothing. */
    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (sheet.isShowing()) sheet.dismiss();
        else if (drawerOpen) closeDrawer();
    }

    // ── Clock and battery ──

    private void readBattery(Intent intent) {
        int level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
        battery = level >= 0 && scale > 0 ? level * 100 / scale : -1;
        int status = intent.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
        charging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL;
    }

    private void refreshStatus() {
        long now = System.currentTimeMillis();
        TimeZone zone = TimeZone.getDefault();
        home.setTime(Dtg.clock(now, zone), Dtg.format(now, zone), Dtg.weekday(now, zone) + " // " + Dtg.date(now, zone));
        home.setBattery(battery, charging, Precedence.ofBattery(battery, charging));
    }

    // ── The list of applications ──

    private void reload() {
        packagesChanged = false;
        final int mine = ++generation;
        new Thread(new Runnable() {
            @Override public void run() {
                final List<Entry> loaded = Apps.load(HomeActivity.this);
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        if (mine == generation && !isDestroyed()) apply(loaded);
                    }
                });
            }
        }, "wille-apps").start();
    }

    private void apply(List<Entry> loaded) {
        apps = loaded;
        byKey = new HashMap<>();
        for (Entry entry : loaded) byKey.put(entry.key(), entry);
        icons.clear();
        if (!store.hasPins()) store.setPins(Defaults.pick(loaded));
        refreshLists();
    }

    private void refreshLists() {
        List<Entry> visible = AppIndex.without(apps, store.hidden());
        String mode = store.icons();
        drawer.setApps(visible, icons, mode);
        home.setPinned(KeyList.resolve(store.pins(), byKey), icons, mode);
        home.setCount(visible.size());
    }

    // ── The curtain between the home screen and the list ──

    private void openDrawer() {
        if (busy || drawerOpen) return;
        sweep(true, new Runnable() {
            @Override public void run() {
                drawerOpen = true;
                drawer.reset();
                drawer.setVisibility(View.VISIBLE);
                home.setVisibility(View.GONE);
            }
        });
    }

    private void closeDrawer() {
        if (busy || !drawerOpen) return;
        sweep(false, new Runnable() {
            @Override public void run() {
                drawerOpen = false;
                drawer.reset();
                drawer.setVisibility(View.GONE);
                home.setVisibility(View.VISIBLE);
            }
        });
    }

    /** Covers the screen, runs the change while it is covered, then uncovers. Moving up opens, moving down closes. */
    private void sweep(final boolean up, final Runnable whileCovered) {
        busy = true;
        if (store.reduced()) {
            whileCovered.run();
            busy = false;
            return;
        }
        curtain.setVisibility(View.VISIBLE);
        ValueAnimator cover = ValueAnimator.ofFloat(0f, 1f);
        cover.setDuration(Style.COVER_MS);
        cover.setInterpolator(Style.COVER);
        cover.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
            @Override public void onAnimationUpdate(ValueAnimator a) {
                curtain.cover(up, (Float) a.getAnimatedValue());
            }
        });
        cover.addListener(new AnimatorListenerAdapter() {
            @Override public void onAnimationEnd(Animator a) {
                whileCovered.run();
                ValueAnimator reveal = ValueAnimator.ofFloat(0f, 1f);
                reveal.setDuration(Style.REVEAL_MS);
                reveal.setInterpolator(Style.REVEAL);
                reveal.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                    @Override public void onAnimationUpdate(ValueAnimator b) {
                        curtain.reveal(up, (Float) b.getAnimatedValue());
                    }
                });
                reveal.addListener(new AnimatorListenerAdapter() {
                    @Override public void onAnimationEnd(Animator b) {
                        curtain.setVisibility(View.GONE);
                        busy = false;
                    }
                });
                reveal.start();
            }
        });
        cover.start();
    }

    // ── Option cards ──

    private String title(Entry entry) {
        return entry.label.toUpperCase(Locale.ROOT);
    }

    private void optionsFromHome(final Entry entry) {
        List<SheetView.Item> items = new ArrayList<>();
        items.add(new SheetView.Item("MOVE UP", "", new Runnable() {
            @Override public void run() { store.setPins(KeyList.move(store.pins(), entry.key(), -1)); refreshLists(); }
        }, false));
        items.add(new SheetView.Item("MOVE DOWN", "", new Runnable() {
            @Override public void run() { store.setPins(KeyList.move(store.pins(), entry.key(), 1)); refreshLists(); }
        }, false));
        items.add(new SheetView.Item("UNPIN", "", new Runnable() {
            @Override public void run() { store.setPins(KeyList.remove(store.pins(), entry.key())); refreshLists(); }
        }, false));
        items.add(infoItem(entry));
        sheet.show(title(entry), items, true);
    }

    private void optionsFromDrawer(final Entry entry) {
        List<SheetView.Item> items = new ArrayList<>();
        List<String> pins = store.pins();
        String heading = title(entry);
        if (pins.contains(entry.key())) {
            items.add(new SheetView.Item("UNPIN FROM HOME", "", new Runnable() {
                @Override public void run() { store.setPins(KeyList.remove(store.pins(), entry.key())); refreshLists(); }
            }, false));
        } else if (pins.size() < KeyList.MAX) {
            items.add(new SheetView.Item("PIN TO HOME", "", new Runnable() {
                @Override public void run() { store.setPins(KeyList.add(store.pins(), entry.key(), KeyList.MAX)); refreshLists(); }
            }, false));
        } else {
            heading += " // HOME IS FULL";
        }
        items.add(infoItem(entry));
        items.add(new SheetView.Item("HIDE", "", new Runnable() {
            @Override public void run() {
                Set<String> hidden = store.hidden();
                hidden.add(entry.key());
                store.setHidden(hidden);
                store.setPins(KeyList.remove(store.pins(), entry.key()));
                refreshLists();
            }
        }, false));
        items.add(new SheetView.Item("UNINSTALL", "", new Runnable() {
            @Override public void run() {
                startSafely(new Intent(Intent.ACTION_DELETE, Uri.fromParts("package", entry.pkg, null)));
            }
        }, false));
        sheet.show(heading, items, true);
    }

    private SheetView.Item infoItem(final Entry entry) {
        return new SheetView.Item("APPLICATION INFO", "", new Runnable() {
            @Override public void run() {
                startSafely(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", entry.pkg, null)));
            }
        }, false);
    }

    /** A long press on an empty place of the home screen. Rows that change a value keep the card open. */
    private void showSettings(boolean animate) {
        List<SheetView.Item> items = new ArrayList<>();
        items.add(new SheetView.Item("ICONS", store.icons().toUpperCase(Locale.ROOT), new Runnable() {
            @Override public void run() {
                store.setIcons(Choice.next(Store.ICONS, store.icons()));
                refreshLists();
                showSettings(false);
            }
        }, true));
        items.add(new SheetView.Item("MOTION", store.reduced() ? "REDUCED" : "FULL", new Runnable() {
            @Override public void run() {
                store.setReduced(!store.reduced());
                sheet.setReduced(store.reduced());
                showSettings(false);
            }
        }, true));
        items.add(new SheetView.Item("RESTORE HIDDEN", String.valueOf(store.hidden().size()), new Runnable() {
            @Override public void run() {
                store.setHidden(new ArrayList<String>());
                refreshLists();
                showSettings(false);
            }
        }, true));
        items.add(new SheetView.Item("DEFAULT HOME APP", "", new Runnable() {
            @Override public void run() { startSafely(new Intent(Settings.ACTION_HOME_SETTINGS)); }
        }, false));
        items.add(new SheetView.Item("SYSTEM SETTINGS", "", new Runnable() {
            @Override public void run() { startSafely(new Intent(Settings.ACTION_SETTINGS)); }
        }, false));
        sheet.show("WILLE HOME // SETTINGS", items, animate);
    }

    private void startSafely(Intent intent) {
        try {
            startActivity(intent);
        } catch (RuntimeException cannot) {
            Toast.makeText(this, "CANNOT OPEN", Toast.LENGTH_SHORT).show();
        }
    }
}
