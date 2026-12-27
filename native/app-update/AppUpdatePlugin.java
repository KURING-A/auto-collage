package io.github.kuring_a.collage;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.util.Log;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.google.android.play.core.appupdate.AppUpdateInfo;
import com.google.android.play.core.appupdate.AppUpdateManager;
import com.google.android.play.core.appupdate.AppUpdateManagerFactory;
import com.google.android.play.core.appupdate.AppUpdateOptions;
import com.google.android.play.core.install.model.AppUpdateType;
import com.google.android.play.core.install.model.UpdateAvailability;

/**
 * 자동 콜라주 — Google Play 인앱 업데이트 플러그인 (안드로이드)
 *
 *   Play 스토어에 새 버전이 올라오면 앱 시작·포그라운드 복귀(onResume) 때 Google Play 에 확인하고
 *   AppUpdateType.IMMEDIATE(즉시 업데이트) 플로우로 Play 업데이트 화면을 바로 띄운다.
 *   Play 스토어에서 설치한 앱(내부 테스트·비공개 테스트 포함)에서만 동작하고, 그 밖(직접 설치 APK 등)에서는
 *   조용히 넘어간다.
 *
 *   · 사용자가 업데이트를 취소하고 앱으로 돌아오면 onResume 이 곧바로 다시 불린다.
 *     같은 화면을 반복해 띄우지 않도록 자동 안내는 10분에 한 번만 띄운다
 *     (진행 중이던 즉시 업데이트가 멈춘 DEVELOPER_TRIGGERED_UPDATE_IN_PROGRESS 는 예외 없이 이어 간다).
 *
 *   JS 브리지(native-bridge.js) 호출:
 *     AppUpdate.getVersion()      → { versionName, versionCode, packageName }
 *     AppUpdate.checkForUpdate()  → { updateAvailability, isUpdateAvailable, availableVersionCode, immediateAllowed, ... }
 *     AppUpdate.startUpdate()     → { started: true|false, ...checkForUpdate 와 같은 필드 }
 */
@CapacitorPlugin(name = "AppUpdate")
public class AppUpdatePlugin extends Plugin {
    private static final String TAG = "AppUpdate";
    private static final int REQUEST_CODE_UPDATE = 0xAC01;
    /* 업데이트를 취소하고 돌아온 직후 다시 띄우지 않기 위한 자동 안내 간격 */
    private static final long AUTO_PROMPT_COOLDOWN_MS = 10L * 60L * 1000L;

    private AppUpdateManager appUpdateManager;
    private long lastAutoPromptAt = 0L;

    private AppUpdateManager manager() {
        if (appUpdateManager == null) {
            appUpdateManager = AppUpdateManagerFactory.create(getContext().getApplicationContext());
        }
        return appUpdateManager;
    }

    /** 현재 앱 버전 — version.json 의 nativeVersion·minNativeVersion 과 견주는 값 */
    @PluginMethod
    public void getVersion(PluginCall call) {
        try {
            Context ctx = getContext();
            PackageManager pm = ctx.getPackageManager();
            PackageInfo pi = pm.getPackageInfo(ctx.getPackageName(), 0);
            JSObject ret = new JSObject();
            ret.put("packageName", ctx.getPackageName());
            ret.put("versionName", pi.versionName == null ? "" : pi.versionName);
            long code = Build.VERSION.SDK_INT >= Build.VERSION_CODES.P ? pi.getLongVersionCode() : (long) pi.versionCode;
            ret.put("versionCode", code);
            call.resolve(ret);
        } catch (Exception e) {
            call.reject("앱 버전을 읽지 못했습니다: " + e.getMessage(), "VERSION_FAILED", e);
        }
    }

    /** Play 스토어에 새 버전이 있는지 확인한다(업데이트 화면은 띄우지 않는다) */
    @PluginMethod
    public void checkForUpdate(PluginCall call) {
        try {
            manager().getAppUpdateInfo()
                    .addOnSuccessListener(info -> call.resolve(infoJson(info)))
                    .addOnFailureListener(e -> call.reject(
                            "Play 업데이트 정보를 확인하지 못했습니다: " + e.getMessage(), "CHECK_FAILED", e));
        } catch (Exception e) {
            call.reject("Play 업데이트 정보를 확인하지 못했습니다: " + e.getMessage(), "CHECK_FAILED", e);
        }
    }

    /** 새 버전이 있으면 IMMEDIATE(즉시 업데이트) 플로우를 시작한다. 시작 여부(started)를 돌려준다 */
    @PluginMethod
    public void startUpdate(PluginCall call) {
        try {
            manager().getAppUpdateInfo()
                    .addOnSuccessListener(info -> {
                        JSObject ret = infoJson(info);
                        int av = info.updateAvailability();
                        boolean canStart = (av == UpdateAvailability.UPDATE_AVAILABLE
                                || av == UpdateAvailability.DEVELOPER_TRIGGERED_UPDATE_IN_PROGRESS);
                        boolean allowed = false;
                        try {
                            allowed = info.isUpdateTypeAllowed(AppUpdateType.IMMEDIATE);
                        } catch (Exception ignored) { }
                        if (!canStart || !allowed) {
                            ret.put("started", false);
                            ret.put("reason", !canStart ? "NOT_AVAILABLE" : "NOT_ALLOWED");
                            call.resolve(ret);
                            return;
                        }
                        boolean started = startImmediate(info);
                        ret.put("started", started);
                        ret.put("reason", started ? "STARTED" : "START_FAILED");
                        call.resolve(ret);
                    })
                    .addOnFailureListener(e -> call.reject(
                            "Play 업데이트를 시작하지 못했습니다: " + e.getMessage(), "START_FAILED", e));
        } catch (Exception e) {
            call.reject("Play 업데이트를 시작하지 못했습니다: " + e.getMessage(), "START_FAILED", e);
        }
    }

    /** 앱 시작·포그라운드 복귀(onResume) 때마다 새 버전을 확인해 바로 IMMEDIATE 업데이트 화면을 띄운다 */
    @Override
    protected void handleOnResume() {
        super.handleOnResume();
        autoCheckOnResume();
    }

    private void autoCheckOnResume() {
        try {
            if (getActivity() == null || getActivity().isFinishing()) return;
            manager().getAppUpdateInfo()
                    .addOnSuccessListener(info -> {
                        int av = info.updateAvailability();
                        boolean resumeInProgress = av == UpdateAvailability.DEVELOPER_TRIGGERED_UPDATE_IN_PROGRESS;
                        boolean available = av == UpdateAvailability.UPDATE_AVAILABLE;
                        if (!resumeInProgress && !available) return;
                        boolean allowed = false;
                        try {
                            allowed = info.isUpdateTypeAllowed(AppUpdateType.IMMEDIATE);
                        } catch (Exception ignored) { }
                        if (!allowed) return;
                        long now = System.currentTimeMillis();
                        /* 사용자가 업데이트를 취소하고 돌아온 직후 다시 띄우지 않는다 — 10분에 한 번 */
                        if (available && lastAutoPromptAt > 0 && now - lastAutoPromptAt < AUTO_PROMPT_COOLDOWN_MS) return;
                        lastAutoPromptAt = now;
                        boolean started = startImmediate(info);
                        Log.i(TAG, "auto immediate update: availability=" + av + " started=" + started);
                    })
                    .addOnFailureListener(e -> Log.d(TAG, "auto update check skipped: " + e.getMessage()));
        } catch (Exception e) {
            Log.d(TAG, "auto update check skipped: " + e.getMessage());
        }
    }

    /** IMMEDIATE 업데이트 플로우 시작 — 결과는 Activity 의 onActivityResult(REQUEST_CODE_UPDATE)로 온다 */
    private boolean startImmediate(AppUpdateInfo info) {
        try {
            AppUpdateOptions options = AppUpdateOptions.newBuilder(AppUpdateType.IMMEDIATE).build();
            return manager().startUpdateFlowForResult(info, getActivity(), options, REQUEST_CODE_UPDATE);
        } catch (Exception e) {
            Log.w(TAG, "startUpdateFlowForResult failed: " + e.getMessage());
            return false;
        }
    }

    private JSObject infoJson(AppUpdateInfo info) {
        JSObject ret = new JSObject();
        try {
            int av = info.updateAvailability();
            ret.put("updateAvailability", av);
            ret.put("isUpdateAvailable", av == UpdateAvailability.UPDATE_AVAILABLE);
            ret.put("isUpdateInProgress", av == UpdateAvailability.DEVELOPER_TRIGGERED_UPDATE_IN_PROGRESS);
            ret.put("availableVersionCode", info.availableVersionCode());
            ret.put("updatePriority", info.updatePriority());
            ret.put("immediateAllowed", info.isUpdateTypeAllowed(AppUpdateType.IMMEDIATE));
            ret.put("flexibleAllowed", info.isUpdateTypeAllowed(AppUpdateType.FLEXIBLE));
            ret.put("packageName", info.packageName());
        } catch (Exception e) {
            Log.w(TAG, "infoJson failed: " + e.getMessage());
        }
        return ret;
    }
}
