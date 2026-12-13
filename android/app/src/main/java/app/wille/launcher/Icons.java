package app.wille.launcher;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;

import java.util.HashMap;

import app.wille.launcher.logic.Entry;

/** Application icons drawn once at the size of a row and kept; null when an application has none. */
final class Icons {
    private final PackageManager pm;
    private final int size;
    private final HashMap<String, Bitmap> cache = new HashMap<>();

    Icons(Context context, int sizePx) {
        pm = context.getPackageManager();
        size = sizePx;
    }

    Bitmap get(Entry entry) {
        String key = entry.key();
        if (!cache.containsKey(key)) cache.put(key, render(entry));
        return cache.get(key);
    }

    void clear() {
        cache.clear();
    }

    private Bitmap render(Entry entry) {
        try {
            Drawable drawable = pm.getActivityIcon(new ComponentName(entry.pkg, entry.activity));
            Bitmap bitmap = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
            drawable.setBounds(0, 0, size, size);
            drawable.draw(new Canvas(bitmap));
            return bitmap;
        } catch (PackageManager.NameNotFoundException | RuntimeException gone) {
            return null;
        }
    }
}
