package app.wille.launcher;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

import app.wille.launcher.logic.AppIndex;
import app.wille.launcher.logic.Entry;

/** The installed applications that can be launched, and launching one. */
final class Apps {
    private Apps() {}

    static List<Entry> load(Context context) {
        PackageManager pm = context.getPackageManager();
        Intent main = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<Entry> out = new ArrayList<>();
        for (ResolveInfo found : pm.queryIntentActivities(main, 0)) {
            ActivityInfo info = found.activityInfo;
            if (info.packageName.equals(context.getPackageName())) continue;   // not ourselves
            CharSequence label = found.loadLabel(pm);
            out.add(new Entry(info.packageName, info.name, label == null ? info.packageName : label.toString()));
        }
        return AppIndex.sorted(out);
    }

    static void launch(Context context, Entry entry) {
        Intent intent = new Intent(Intent.ACTION_MAIN)
                .addCategory(Intent.CATEGORY_LAUNCHER)
                .setComponent(new ComponentName(entry.pkg, entry.activity))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
        try {
            context.startActivity(intent);
        } catch (RuntimeException cannot) {
            Toast.makeText(context, "CANNOT OPEN " + entry.label.toUpperCase(), Toast.LENGTH_SHORT).show();
        }
    }
}
