package io.github.kuring_a.collage;

import android.Manifest;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.Log;

import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;

/**
 * 자동 콜라주 — 갤러리 직접 저장 플러그인 (안드로이드)
 *
 *   공유 시트·카톡을 거치지 않고 MediaStore.Images 에 바로 insert 해서
 *   사진 앱(갤러리)의 "자동 콜라주" 앨범(Pictures/자동 콜라주)에 저장한다.
 *
 *   · Android 10(API 29) 이상: Scoped Storage — 권한 없이 RELATIVE_PATH 로 Pictures/자동 콜라주 에 저장.
 *   · Android 9(API 28) 이하: WRITE_EXTERNAL_STORAGE 권한(최대 SDK 28)을 받은 뒤 Pictures/자동 콜라주 에 쓰고
 *     MediaScanner 로 갤러리에 등록한다.
 *
 *   JS 브리지(native-bridge.js) 호출:
 *     SaveToGallery.saveImage({ data: base64, name: '2026-12-18_자동콜라주_001.jpg', mime: 'image/jpeg', album: '자동 콜라주' })
 *     → { uri, name, album: 'Pictures/자동 콜라주' }
 */
@CapacitorPlugin(
        name = "SaveToGallery",
        permissions = {
                @Permission(alias = "storage", strings = { Manifest.permission.WRITE_EXTERNAL_STORAGE })
        }
)
public class SaveToGalleryPlugin extends Plugin {
    private static final String DEFAULT_ALBUM = "자동 콜라주";
    private static final String DEFAULT_NAME = "collage.jpg";
    private static final String DEFAULT_MIME = "image/jpeg";
    private static final String TAG = "SaveToGallery";

    @PluginMethod
    public void saveImage(PluginCall call) {
        String data = call.getString("data");
        if (data == null || data.isEmpty()) {
            call.reject("이미지 데이터가 없습니다", "NO_DATA");
            return;
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q && getPermissionState("storage") != PermissionState.GRANTED) {
            requestPermissionForAlias("storage", call, "storagePermissionCallback");
            return;
        }
        save(call, data, safeName(call.getString("name")), safeMime(call.getString("mime")), safeAlbum(call.getString("album")));
    }

    @PermissionCallback
    private void storagePermissionCallback(PluginCall call) {
        if (getPermissionState("storage") != PermissionState.GRANTED) {
            call.reject("갤러리에 저장할 저장소 권한이 없습니다", "PERMISSION_DENIED");
            return;
        }
        String data = call.getString("data");
        if (data == null || data.isEmpty()) {
            call.reject("이미지 데이터가 없습니다", "NO_DATA");
            return;
        }
        save(call, data, safeName(call.getString("name")), safeMime(call.getString("mime")), safeAlbum(call.getString("album")));
    }

    private static String safeName(String s) {
        if (s == null) return DEFAULT_NAME;
        String t = s.replaceAll("[\\\\/:*?\"<>|]", "_").trim();
        return t.isEmpty() ? DEFAULT_NAME : t;
    }

    private static String safeAlbum(String s) {
        if (s == null) return DEFAULT_ALBUM;
        String t = s.replaceAll("[\\\\/:*?\"<>|]", "_").trim();
        return t.isEmpty() ? DEFAULT_ALBUM : t;
    }

    private static String safeMime(String s) {
        if (s == null) return DEFAULT_MIME;
        String t = s.trim();
        return (t.startsWith("image/") ? t : DEFAULT_MIME);
    }

    private void save(PluginCall call, String data, String name, String mime, String album) {
        byte[] bytes;
        try {
            String b64 = data;
            int comma = b64.indexOf(',');
            if (comma >= 0) b64 = b64.substring(comma + 1);
            bytes = Base64.decode(b64, Base64.DEFAULT);
        } catch (Exception e) {
            call.reject("이미지 데이터를 읽지 못했습니다: " + e.getMessage(), "DECODE_FAILED", e);
            return;
        }

        Context ctx = getContext();
        Uri uri = null;
        boolean pending = false;
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                ContentResolver resolver = ctx.getContentResolver();
                ContentValues values = new ContentValues();
                values.put(MediaStore.Images.Media.DISPLAY_NAME, name);
                values.put(MediaStore.Images.Media.MIME_TYPE, mime);
                values.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/" + album);
                values.put(MediaStore.Images.Media.IS_PENDING, 1);
                uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
                if (uri == null) {
                    call.reject("갤러리에 저장할 위치를 만들지 못했습니다", "INSERT_FAILED");
                    return;
                }
                pending = true;
                try (OutputStream os = resolver.openOutputStream(uri)) {
                    if (os == null) throw new IllegalStateException("openOutputStream returned null");
                    os.write(bytes);
                    os.flush();
                }
                /* IS_PENDING 을 0 으로 돌려야 갤러리·다른 앱에 보인다. update 가 0건이면 그 상태로 남지 않게 지운다. */
                ContentValues done = new ContentValues();
                done.put(MediaStore.Images.Media.IS_PENDING, 0);
                int updated = resolver.update(uri, done, null, null);
                if (updated <= 0) throw new IllegalStateException("IS_PENDING update returned " + updated);
                pending = false;
            } else {
                File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES), album);
                if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("mkdirs failed: " + dir);
                File out = new File(dir, name);
                try (FileOutputStream fos = new FileOutputStream(out)) {
                    fos.write(bytes);
                    fos.flush();
                }
                MediaScannerConnection.scanFile(ctx, new String[]{ out.getAbsolutePath() }, new String[]{ mime }, null);
                uri = Uri.fromFile(out);
                try (Cursor c = ctx.getContentResolver().query(
                        MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                        new String[]{ MediaStore.Images.Media._ID },
                        MediaStore.Images.Media.DATA + "=?",
                        new String[]{ out.getAbsolutePath() }, null)) {
                    if (c != null && c.moveToFirst()) {
                        long id = c.getLong(0);
                        uri = Uri.withAppendedPath(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, String.valueOf(id));
                    }
                } catch (Exception ignored) { }
            }
            JSObject ret = new JSObject();
            ret.put("uri", uri.toString());
            ret.put("name", name);
            ret.put("album", Environment.DIRECTORY_PICTURES + "/" + album);
            call.resolve(ret);
        } catch (Exception e) {
            Log.e(TAG, "gallery save failed: " + e.getMessage(), e);
            /* 쓰다가 실패한 반쪽(IS_PENDING=1) 항목이 갤러리에 남지 않게 정리한다 */
            if (pending && uri != null) {
                try { ctx.getContentResolver().delete(uri, null, null); } catch (Exception ignored) { }
            }
            call.reject("갤러리 저장 실패: " + e.getMessage(), "SAVE_FAILED", e);
        }
    }
}
