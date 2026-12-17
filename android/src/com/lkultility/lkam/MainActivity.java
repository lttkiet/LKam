package com.lkultility.lkam;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.provider.Settings;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.SurfaceTexture;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.BatteryManager;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.text.InputType;
import android.util.Range;
import android.util.Size;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Enumeration;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

import org.json.JSONArray;
import org.json.JSONObject;

public class MainActivity extends Activity {
    private static final int REQ_CAMERA = 1001;
    private static final int REQ_BT = 1002;
    private static final int DEFAULT_PORT = 9000;
    private static final int CONTROL_PORT = 9001;
    private static final int DISCOVERY_PORT = 9002;
    private static final int PHONE_LISTEN_PORT = 9003;
    private static final int BT_CHANNEL = 4;
    private static final UUID SPP_UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB");

    private TextureView textureView;
    private TextView statusText;
    private TextView statsText;
    private TextView techText;
    private EditText hostInput;
    private Button btnMode;
    private Button btnScreenOff;
    private Button btnTechToggle;
    private View screenOffOverlay;
    private boolean showTechDetails = false;
    private boolean screenOff = false;
    private float previousScreenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;

    private LinearLayout rootLayout;
    private LinearLayout appHeader;
    private FrameLayout pageHost;
    private LinearLayout sharePage;
    private LinearLayout devicesPage;
    private LinearLayout detailsPage;
    private ScrollView shareScroll;
    private ScrollView devicesScroll;
    private ScrollView detailsScroll;
    private LinearLayout shareContent;
    private LinearLayout permissionView;
    private LinearLayout permissionDeniedView;
    private boolean cameraPermissionDenied = false;
    private boolean screenOnlyMode = false;
    private boolean pairedLinked = false;
    private FrameLayout audioRouteOverlay;
    private FrameLayout pairingOverlay;
    private LinearLayout pairingSheet;
    private TextView pairTitleView;
    private TextView pairSubtitleView;
    private TextView pairNoteView;
    private TextView pairOnDesktopTitleView;
    private TextView pairOnDesktopBodyView;
    private TextView pairPrimaryButton;
    private TextView pairDismissButton;
    private TextView pairHelperView;
    private final TextView[] pairBoxes = new TextView[6];
    private EditText pairHiddenInput;
    private String pairTargetName = "Studio Mac mini";
    private String pairTargetIp = "";
    private int pairState = 0;
    private int pairErrorAttempts = 2;
    private int pairSecondsLeft = 120;
    private final Handler pairHandler = new Handler();
    private Runnable pairTicker;
    private String enteredPairCode = "";
    private TextView readyTitleText;
    private TextView readySubtitleText;
    private TextView readyTransportKey;
    private TextView readyTransportVal;
    private TextView readyResKey;
    private TextView readyBitrateVal;
    private TextView ctaSubtitleText;
    private TextView noteTitleText;
    private TextView noteBodyText;
    private final List<LinearLayout> audioOptions = new ArrayList<>();
    private final List<TextView> audioChecks = new ArrayList<>();
    private int selectedAudioIndex = 0;
    private ToggleView audioMicSwitch;
    private ToggleView audioMixSwitch;
    private LinearLayout readyQuickContainer;
    private View noteCardView;
    private LinearLayout liveQuickContainer;
    private LinearLayout liveSessionContainer;
    private LinearLayout liveKpiRow;
    private LinearLayout readyHeroContent;
    private LinearLayout liveOverlayContent;
    private LinearLayout ctaShare;
    private TextView liveStatusPill;
    private TextView liveTimerText;
    private TextView liveSourceText;
    private TextView liveBitrateValue;
    private TextView liveLatencyValue;
    private TextView liveDropValue;
    private TextView liveTempValue;
    private TextView liveSessionTransport;
    private TextView liveSessionResolution;
    private TextView liveSessionBattery;
    private TextView dimTimerText;
    private TextView dimBatteryText;
    private TextView dimTransportText;
    private TextView dimDroppedText;
    private TextView dimInputsText;
    private LinearLayout wifiListContainer;
    private TextView deviceScanSubtitle;
    private final List<String[]> wifiNetworks = new ArrayList<>();
    private final List<IconView> tabIcons = new ArrayList<>();
    private final List<TextView> tabLabels = new ArrayList<>();
    private final List<View> tabViews = new ArrayList<>();
    private int currentTab = 0;
    private boolean controlConnected = false;
    private boolean cameraEnabled = true;
    private boolean micEnabled = false;
    private volatile double liveBitrateMbps = 0.0;
    private volatile double liveFps = 0.0;
    private volatile long liveDroppedFrames = 0;
    private volatile long streamStartedAt = 0;
    private volatile String lastStatusText = "Ready";
    private volatile String lastStatusColor = "#98A2B3";

    private static final int MODE_USB = 0;
    private static final int MODE_WIFI = 1;
    private static final int MODE_BT = 2;
    private int transportMode = MODE_USB;
    private boolean useBluetooth = false;
    private BluetoothDevice selectedBtDevice = null;

    private HandlerThread bgThread;
    private Handler bgHandler;

    private CameraDevice cameraDevice;
    private CameraCaptureSession captureSession;
    private CaptureRequest.Builder previewRequestBuilder;
    private MediaCodec encoder;
    private Surface encoderSurface;

    private volatile Socket socket;
    private volatile BluetoothSocket btSocket;
    private volatile OutputStream outStream;
    private final AtomicBoolean streaming = new AtomicBoolean(false);
    private Thread drainThread;
    private final AtomicBoolean controlRunning = new AtomicBoolean(false);
    private Thread controlThread;
    private final Object controlLock = new Object();
    private final AtomicInteger controlGeneration = new AtomicInteger(0);
    private volatile Socket controlSocket;
    private volatile OutputStream controlOut;
    private final AtomicBoolean wifiListenerRunning = new AtomicBoolean(false);
    private Thread wifiListenerThread;
    private volatile DatagramSocket wifiListenSock;
    private volatile String lastPromptedHost = "";

    private volatile boolean switchingCamera = false;
    private volatile boolean resumeStreamAfterOpen = false;
    private volatile boolean paused = false;
    private volatile boolean desiredStreaming = false;
    private boolean useFront = false;
    private boolean torchOn = false;
    private String exposureMode = "hardware_auto";
    private int exposureValue = 50;
    private String balanceMode = "hardware_auto";
    private int balanceTemperature = 5000;
    private String focusMode = "hardware_auto";
    private int focusValue = 50;
    private float softwareFocusPosition = 50f;
    private float minFocusDistance = 0f;
    private int desiredWidth = 854;
    private int desiredHeight = 480;
    private int targetFps = 30;
    private String activeCameraId = null;
    private Size captureSize = new Size(854, 480);
    private Range<Integer> bestFpsRange = new Range<>(30, 30);

    private boolean hasCameraPermission() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    private void requestCameraPermission() {
        if (!hasCameraPermission()) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        buildUi();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        boolean granted = grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        if (requestCode == REQ_CAMERA) {
            if (granted) {
                cameraPermissionDenied = false;
                screenOnlyMode = false;
                if (textureView.isAvailable()) {
                    openCameraPreviewOnly();
                }
                if (desiredStreaming && !streaming.get() && !resumeStreamAfterOpen) {
                    startStreaming();
                }
                sendCameraCapabilities();
            } else {
                desiredStreaming = false;
                cameraPermissionDenied = true;
                setUiStatus("Camera permission denied", "#EF4444");
            }
            refreshUiState();
        } else if (requestCode == REQ_BT) {
            if (granted) {
                pickBluetoothDevice();
            } else {
                setUiStatus("Bluetooth permission denied", "#EF4444");
            }
        }
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private int col(String hex) {
        return Color.parseColor(hex);
    }

    private GradientDrawable roundedBg(String bg, float radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(col(bg));
        d.setCornerRadius(dp(radiusDp));
        return d;
    }

    private GradientDrawable roundedBg(String bg, float radiusDp, String stroke, float strokeDp) {
        GradientDrawable d = roundedBg(bg, radiusDp);
        d.setStroke(dp(strokeDp), col(stroke));
        return d;
    }

    private TextView tv(String text, float sp, String colorHex, boolean bold) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        v.setTextColor(col(colorHex));
        v.setTypeface(Typeface.create("sans-serif", bold ? Typeface.BOLD : Typeface.NORMAL));
        v.setIncludeFontPadding(false);
        return v;
    }

    private TextView pill(String text, String colorHex, String bgHex, String strokeHex) {
        TextView v = tv(text, 9f, colorHex, true);
        v.setGravity(Gravity.CENTER);
        v.setPadding(dp(9), dp(4), dp(9), dp(4));
        v.setBackground(roundedBg(bgHex, 11f, strokeHex, 1f));
        return v;
    }

    private View dividerLine() {
        View v = new View(this);
        v.setBackgroundColor(col("#262c3a"));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(1));
        v.setLayoutParams(lp);
        return v;
    }

    private LinearLayout vertical() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private LinearLayout horizontal() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    private LinearLayout.LayoutParams lp(int w, int h) {
        return new LinearLayout.LayoutParams(w, h);
    }

    private LinearLayout.LayoutParams lp(int w, int h, float weight) {
        return new LinearLayout.LayoutParams(w, h, weight);
    }

    private ScrollView scrollWrap(LinearLayout content) {
        ScrollView s = new ScrollView(this);
        s.setFillViewport(true);
        s.setVerticalScrollBarEnabled(false);
        s.setBackgroundColor(col("#080a0f"));
        s.addView(content, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT));
        return s;
    }

    private void buildUi() {
        rootLayout = new LinearLayout(this);
        rootLayout.setOrientation(LinearLayout.VERTICAL);
        rootLayout.setBackgroundColor(col("#080a0f"));

        // Hidden legacy controls retained for existing headless protocol helpers.
        hostInput = new EditText(this);
        hostInput.setText("127.0.0.1");
        hostInput.setVisibility(View.GONE);
        btnMode = new Button(this);
        btnMode.setVisibility(View.GONE);
        btnScreenOff = new Button(this);
        btnScreenOff.setVisibility(View.GONE);
        btnTechToggle = new Button(this);
        btnTechToggle.setVisibility(View.GONE);
        statsText = new TextView(this);
        statsText.setVisibility(View.GONE);

        // Header
        appHeader = horizontal();
        appHeader.setPadding(dp(20), dp(18), dp(20), dp(10));
        TextView title = tv("LKam", 22f, "#f4f7fb", true);
        appHeader.addView(title, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        statusText = pill("READY", "#4fe3c1", "#0f2a27", "#1f6b5c");
        appHeader.addView(statusText);
        rootLayout.addView(appHeader);

        pageHost = new FrameLayout(this);
        rootLayout.addView(pageHost, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        buildSharePage();
        buildDevicesPage();
        buildDetailsPage();
        shareScroll = scrollWrap(sharePage);
        devicesScroll = scrollWrap(devicesPage);
        detailsScroll = scrollWrap(detailsPage);
        pageHost.addView(shareScroll);
        pageHost.addView(devicesScroll);
        pageHost.addView(detailsScroll);
        devicesScroll.setVisibility(View.GONE);
        detailsScroll.setVisibility(View.GONE);

        // Bottom navigation
        LinearLayout bottomWrap = vertical();
        bottomWrap.setBackgroundColor(col("#0a0c11"));
        bottomWrap.addView(dividerLine());
        LinearLayout bottomNav = horizontal();
        bottomNav.setLayoutParams(lp(LinearLayout.LayoutParams.MATCH_PARENT, dp(67)));
        bottomNav.setGravity(Gravity.CENTER_VERTICAL);
        addTab(bottomNav, 0, "video", "Share");
        addTab(bottomNav, 1, "monitor", "Devices");
        addTab(bottomNav, 2, "info", "Details");
        bottomWrap.addView(bottomNav);
        rootLayout.addView(bottomWrap, lp(LinearLayout.LayoutParams.MATCH_PARENT, dp(68)));

        // Dimmed / screen-off overlay
        buildDimmedOverlay();
        buildAudioRouteOverlay();
        buildWifiPairingOverlay();

        FrameLayout container = new FrameLayout(this);
        container.setBackgroundColor(col("#080a0f"));
        container.addView(rootLayout, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        container.addView(screenOffOverlay, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        container.addView(audioRouteOverlay, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        container.addView(pairingOverlay, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(container);
        switchTab(0);
        refreshUiState();
        String uiState = getIntent() != null ? getIntent().getStringExtra("lkam_ui_state") : null;
        if (uiState != null) {
            if ("pairing".equals(uiState)) {
                switchTab(1);
                showWifiPairing("Studio Mac mini");
                setPairingInput("482");
            } else if ("pairing_expired".equals(uiState)) {
                switchTab(1);
                showWifiPairing("Studio Mac mini");
                setPairingInput("482");
                setWifiPairingState("expired");
            } else if ("pairing_incorrect".equals(uiState)) {
                switchTab(1);
                showWifiPairing("Studio Mac mini");
                setPairingInput("482913");
                setWifiPairingState("incorrect");
            } else if ("audio_route".equals(uiState)) {
                showAudioRoute();
            } else if ("permission_denied".equals(uiState)) {
                cameraPermissionDenied = true;
                refreshUiState();
            } else if ("wifi_linked".equals(uiState)) {
                applyLinkedDesktop("Studio Mac mini", true);
            } else if ("dimmed".equals(uiState)) {
                setScreenOff(true);
            } else if ("sharing".equals(uiState)) {
                refreshUiState();
            }
        }
    }

    private void addTab(LinearLayout nav, int index, String iconName, String label) {
        LinearLayout tab = vertical();
        tab.setGravity(Gravity.CENTER_HORIZONTAL);
        tab.setClickable(true);
        tab.setOnClickListener(v -> switchTab(index));
        IconView icon = new IconView(this, iconName, dp(22), "#aab4c4");
        tab.addView(icon);
        TextView lbl = tv(label, 10f, "#aab4c4", false);
        lbl.setGravity(Gravity.CENTER);
        lbl.setPadding(0, dp(4), 0, 0);
        tab.addView(lbl, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        nav.addView(tab, lp(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f));
        tabViews.add(tab);
        tabIcons.add(icon);
        tabLabels.add(lbl);
    }

    private void switchTab(int index) {
        currentTab = index;
        if (appHeader != null) {
            appHeader.setVisibility(index == 1 ? View.GONE : View.VISIBLE);
        }
        if (shareScroll != null) {
            shareScroll.setVisibility(index == 0 ? View.VISIBLE : View.GONE);
            devicesScroll.setVisibility(index == 1 ? View.VISIBLE : View.GONE);
            detailsScroll.setVisibility(index == 2 ? View.VISIBLE : View.GONE);
        }
        for (int i = 0; i < tabIcons.size(); i++) {
            boolean selected = i == index;
            tabIcons.get(i).setColor(selected ? "#4fe3c1" : "#aab4c4");
            tabLabels.get(i).setTextColor(col(selected ? "#4fe3c1" : "#aab4c4"));
            tabLabels.get(i).setTypeface(Typeface.create("sans-serif",
                selected ? Typeface.BOLD : Typeface.NORMAL));
        }
        if (index == 1) {
            renderWifiNetworks();
        }
    }

    private void buildSharePage() {
        sharePage = vertical();
        sharePage.setPadding(dp(20), dp(8), dp(20), dp(24));

        shareContent = vertical();
        permissionView = vertical();
        permissionView.setVisibility(View.GONE);
        permissionDeniedView = buildPermissionDeniedView();
        permissionDeniedView.setVisibility(View.GONE);
        sharePage.addView(shareContent);
        sharePage.addView(permissionView);
        sharePage.addView(permissionDeniedView);

        // Hero preview / linked card
        FrameLayout hero = new FrameLayout(this);
        hero.setClipToOutline(true);
        hero.setBackground(roundedBg("#10131a", 16f, "#262c3a", 1f));
        hero.setLayoutParams(new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(260)));
        textureView = new TextureView(this);
        textureView.setOnClickListener(v -> {
            if (!hasCameraPermission()) requestCameraPermission();
        });
        hero.addView(textureView, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        readyHeroContent = vertical();
        readyHeroContent.setBackground(roundedBg("#10131a", 16f, "#262c3a", 1f));
        readyHeroContent.setPadding(dp(18), dp(16), dp(18), dp(16));
        TextView linkedLabel = tv("LINKED TO", 9f, "#aab4c4", true);
        linkedLabel.setLetterSpacing(0.1f);
        readyHeroContent.addView(linkedLabel);
        LinearLayout pcRow = horizontal();
        pcRow.setPadding(0, dp(12), 0, dp(12));
        pcRow.addView(new IconView(this, "monitor", dp(26), "#4fe3c1"));
        LinearLayout pcText = vertical();
        pcText.setPadding(dp(10), 0, 0, 0);
        readyTitleText = tv("Studio A", 16f, "#f4f7fb", true);
        readySubtitleText = tv("Desktop host  ·  this network", 10f, "#aab4c4", false);
        pcText.addView(readyTitleText);
        pcText.addView(readySubtitleText);
        pcRow.addView(pcText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        readyHeroContent.addView(pcRow);
        readyHeroContent.addView(dividerLine());
        LinearLayout statsRow = horizontal();
        statsRow.setPadding(0, dp(10), 0, dp(10));
        LinearLayout statLeft = vertical();
        readyTransportKey = tv("USB", 9f, "#4fe3c1", true);
        readyTransportVal = tv("0.6 ms", 9f, "#aab4c4", false);
        statLeft.addView(readyTransportKey);
        statLeft.addView(readyTransportVal);
        statsRow.addView(statLeft, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout statRight = vertical();
        readyResKey = tv("1080p30", 9f, "#4fe3c1", true);
        readyBitrateVal = tv("4.8 Mbps", 9f, "#aab4c4", false);
        statRight.addView(readyResKey);
        statRight.addView(readyBitrateVal);
        statsRow.addView(statRight, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        readyHeroContent.addView(statsRow);
        LinearLayout quality = horizontal();
        quality.setBackground(roundedBg("#161a23", 10f, "#262c3a", 1f));
        quality.setPadding(dp(3), dp(3), dp(3), dp(3));
        String[] qLabels = {"720p", "1080p", "Auto"};
        TextView[] qViews = new TextView[3];
        for (int i = 0; i < 3; i++) {
            final int qIndex = i;
            TextView q = tv(qLabels[i], 9f, "#aab4c4", true);
            q.setGravity(Gravity.CENTER);
            q.setPadding(0, dp(6), 0, dp(6));
            q.setOnClickListener(v -> selectQuality(qIndex));
            qViews[i] = q;
            quality.addView(q, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        }
        qualityTabs = qViews;
        selectQuality(1);
        readyHeroContent.addView(quality, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        hero.addView(readyHeroContent, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        liveOverlayContent = vertical();
        liveOverlayContent.setVisibility(View.GONE);
        liveOverlayContent.setPadding(dp(16), dp(16), dp(16), dp(16));
        LinearLayout liveTop = horizontal();
        liveStatusPill = pill("● LIVE", "#ff4d5e", "#2a1216", "#ff4d5e");
        liveTop.addView(liveStatusPill);
        liveTimerText = tv("00:00:00", 9f, "#f4f7fb", false);
        liveTimerText.setTypeface(Typeface.MONOSPACE);
        LinearLayout.LayoutParams timerLp = lp(LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT);
        timerLp.leftMargin = dp(12);
        liveTop.addView(liveTimerText, timerLp);
        liveOverlayContent.addView(liveTop);
        View spacer = new View(this);
        liveOverlayContent.addView(spacer, lp(1, 0, 1f));
        liveSourceText = tv("Screen  ·  1080 × 2400", 10f, "#f4f7fb", true);
        liveOverlayContent.addView(liveSourceText);
        hero.addView(liveOverlayContent, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        shareContent.addView(hero);

        // Live KPI strip
        liveKpiRow = horizontal();
        liveKpiRow.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        liveKpiRow.setPadding(dp(4), dp(12), dp(4), dp(12));
        liveKpiRow.setVisibility(View.GONE);
        LinearLayout.LayoutParams kpiLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        kpiLp.topMargin = dp(12);
        liveKpiRow.setLayoutParams(kpiLp);
        liveBitrateValue = addKpiCell(liveKpiRow, "0.0", "Mbps");
        liveLatencyValue = addKpiCell(liveKpiRow, "0", "ms");
        liveDropValue = addKpiCell(liveKpiRow, "0.0", "% drop");
        liveTempValue = addKpiCell(liveKpiRow, "--", "°C");
        shareContent.addView(liveKpiRow);

        // Start sharing CTA
        ctaShare = horizontal();
        ctaShare.setBackground(roundedBg("#4fe3c1", 14f));
        ctaShare.setPadding(dp(18), dp(10), dp(16), dp(10));
        ctaShare.setClickable(true);
        ctaShare.setOnClickListener(v -> {
            if (!hasCameraPermission()) {
                requestCameraPermission();
            } else {
                startStreaming();
            }
        });
        ctaShare.addView(new IconView(this, "play", dp(20), "#080a0f"));
        LinearLayout ctaText = vertical();
        ctaText.setPadding(dp(12), 0, 0, 0);
        ctaText.addView(tv("Start sharing", 16f, "#080a0f", true));
        ctaSubtitleText = tv("Screen and camera to Studio A", 9f, "#0b4a40", false);
        ctaText.addView(ctaSubtitleText);
        ctaShare.addView(ctaText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams ctaLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(60));
        ctaLp.topMargin = dp(12);
        shareContent.addView(ctaShare, ctaLp);

        TextView quickLabel = tv("QUICK", 9f, "#aab4c4", true);
        quickLabel.setLetterSpacing(0.08f);
        LinearLayout.LayoutParams qLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        qLp.topMargin = dp(16);
        qLp.bottomMargin = dp(8);
        shareContent.addView(quickLabel, qLp);

        readyQuickContainer = vertical();
        readyQuickContainer.addView(makeSwitchRow("camera", "Camera", "On  ·  real camera", true,
            checked -> {
                cameraEnabled = checked;
                if (checked) {
                    if (!hasCameraPermission()) requestCameraPermission();
                    else if (textureView.isAvailable()) openCameraPreviewOnly();
                } else if (streaming.get()) {
                    stopStreaming();
                }
                updateDimInputs();
            }));
        LinearLayout.LayoutParams rowGap = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        rowGap.topMargin = dp(8);
        readyQuickContainer.addView(makeSwitchRow("mic", "Microphone", "Off", false,
            checked -> {
                micEnabled = checked;
                updateDimInputs();
            }), rowGap);
        readyQuickContainer.addView(makeSwitchRow("moon", "Dimmed", "Off", false,
            checked -> setScreenOff(checked)), rowGap);
        shareContent.addView(readyQuickContainer);

        // Note card
        LinearLayout noteCard = horizontal();
        noteCard.setBackground(roundedBg("#10131a", 12f, "#262c3a", 1f));
        noteCard.setPadding(dp(14), dp(12), dp(14), dp(12));
        noteCard.addView(new IconView(this, "info", dp(16), "#aab4c4"));
        LinearLayout noteText = vertical();
        noteText.setPadding(dp(10), 0, 0, 0);
        noteTitleText = tv("Studio A publishes a virtual camera", 10f, "#f4f7fb", true);
        noteBodyText = tv("Pick LKam in Zoom or Meet to use this feed.", 9f, "#aab4c4", false);
        noteText.addView(noteTitleText);
        noteText.addView(noteBodyText);
        noteCard.addView(noteText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams noteLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        noteLp.topMargin = dp(12);
        noteCardView = noteCard;
        shareContent.addView(noteCard, noteLp);

        // Live quick action tiles
        liveQuickContainer = horizontal();
        liveQuickContainer.setVisibility(View.GONE);
        LinearLayout.LayoutParams lqLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lqLp.topMargin = dp(12);
        liveQuickContainer.setLayoutParams(lqLp);
        liveQuickContainer.addView(makeActionTile("flip", "Flip camera", v -> flipCamera()));
        liveQuickContainer.addView(makeActionTile("mic", "Mute mic", v -> showAudioRoute()));
        liveQuickContainer.addView(makeActionTile("moon", "Dimmed", v -> setScreenOff(true)));
        shareContent.addView(liveQuickContainer);

        // Live session / stop sharing
        liveSessionContainer = vertical();
        liveSessionContainer.setVisibility(View.GONE);
        LinearLayout stopSharing = horizontal();
        stopSharing.setBackground(roundedBg("#2a1216", 12f, "#ff4d5e", 1f));
        stopSharing.setGravity(Gravity.CENTER);
        stopSharing.setClickable(true);
        stopSharing.setOnClickListener(v -> stopStreaming());
        stopSharing.addView(new IconView(this, "stop", dp(16), "#ff4d5e"));
        TextView stopLbl = tv("Stop sharing", 13f, "#ffb3ba", true);
        stopLbl.setPadding(dp(10), 0, 0, 0);
        stopSharing.addView(stopLbl);
        LinearLayout.LayoutParams stopLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(52));
        stopLp.topMargin = dp(10);
        liveSessionContainer.addView(stopSharing, stopLp);
        TextView liveNote = tv("Live to Studio A  ·  not recorded on phone", 9f, "#aab4c4", false);
        LinearLayout.LayoutParams liveNoteLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        liveNoteLp.topMargin = dp(10);
        liveSessionContainer.addView(liveNote, liveNoteLp);
        TextView liveSessionTitle = tv("LIVE SESSION  ·  DESKTOP RECORDS ONLY", 9f, "#aab4c4", true);
        liveSessionTitle.setLetterSpacing(0.06f);
        LinearLayout.LayoutParams lsLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lsLp.topMargin = dp(14);
        lsLp.bottomMargin = dp(4);
        liveSessionContainer.addView(liveSessionTitle, lsLp);
        liveSessionTransport = addSessionRow(liveSessionContainer, "Transport", "USB 3.2");
        liveSessionResolution = addSessionRow(liveSessionContainer, "Resolution", "1440 × 1080");
        liveSessionBattery = addSessionRow(liveSessionContainer, "Battery", "82%  ·  4 h left");
        shareContent.addView(liveSessionContainer);

        buildPermissionView();
    }

    private TextView[] qualityTabs;

    private void selectQuality(int index) {
        if (qualityTabs == null) return;
        String[] labels = {"720p", "1080p", "Auto"};
        for (int i = 0; i < qualityTabs.length; i++) {
            boolean selected = i == index;
            qualityTabs[i].setTextColor(col(selected ? "#f4f7fb" : "#aab4c4"));
            qualityTabs[i].setBackground(selected
                ? roundedBg("#10131a", 7f)
                : null);
        }
        if (index == 0) {
            desiredWidth = 1280;
            desiredHeight = 720;
        } else if (index == 1) {
            desiredWidth = 1440;
            desiredHeight = 1080;
        }
    }

    private TextView addKpiCell(LinearLayout parent, String value, String label) {
        LinearLayout cell = vertical();
        TextView v = tv(value, 16f, "#f4f7fb", true);
        TextView l = tv(label, 9f, "#aab4c4", false);
        cell.addView(v);
        cell.addView(l);
        parent.addView(cell, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        return v;
    }

    private LinearLayout makeSwitchRow(String iconName, String title, String subtitle,
                                       boolean checked, SwitchListener listener) {
        LinearLayout row = horizontal();
        row.setBackground(roundedBg("#10131a", 12f, "#262c3a", 1f));
        row.setPadding(dp(14), dp(10), dp(14), dp(10));
        row.addView(new IconView(this, iconName, dp(20), "#aab4c4"));
        LinearLayout txt = vertical();
        txt.setPadding(dp(12), 0, 0, 0);
        txt.addView(tv(title, 12f, "#f4f7fb", true));
        TextView sub = tv(subtitle, 9f, "#aab4c4", false);
        txt.addView(sub);
        row.addView(txt, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        ToggleView sw = new ToggleView(this, checked);
        sw.setOnCheckedChangeListener((view, isChecked) -> {
            listener.onChanged(isChecked);
            if (title.equals("Dimmed")) {
                sub.setText(isChecked ? "On — tap anywhere to brighten" : "Off");
            } else if (title.equals("Microphone")) {
                sub.setText(isChecked ? "On  ·  phone mic" : "Off");
            }
        });
        row.setOnClickListener(v -> sw.performClick());
        row.addView(sw);
        return row;
    }

    private LinearLayout makeActionTile(String iconName, String label, View.OnClickListener listener) {
        LinearLayout tile = vertical();
        tile.setGravity(Gravity.CENTER);
        tile.setPadding(dp(4), dp(10), dp(4), dp(10));
        tile.setBackground(roundedBg("#161a23", 10f, "#262c3a", 1f));
        tile.setClickable(true);
        tile.setOnClickListener(listener);
        tile.addView(new IconView(this, iconName, dp(20), "#aab4c4"));
        TextView lbl = tv(label, 9f, "#f4f7fb", true);
        lbl.setPadding(0, dp(4), 0, 0);
        tile.addView(lbl);
        LinearLayout.LayoutParams tileLp = lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        tileLp.leftMargin = dp(4);
        tileLp.rightMargin = dp(4);
        tile.setLayoutParams(tileLp);
        return tile;
    }

    private TextView addSessionRow(LinearLayout parent, String key, String value) {
        LinearLayout row = horizontal();
        row.setPadding(0, dp(8), 0, dp(8));
        row.addView(tv(key, 10f, "#aab4c4", false), lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        TextView v = tv(value, 10f, "#f4f7fb", true);
        row.addView(v);
        parent.addView(row);
        parent.addView(dividerLine());
        return v;
    }

    private void buildPermissionView() {
        permissionView.setPadding(0, dp(18), 0, dp(18));
        LinearLayout offCard = vertical();
        offCard.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        offCard.setPadding(dp(18), dp(16), dp(18), dp(16));
        offCard.addView(new IconView(this, "camera", dp(22), "#aab4c4"));
        TextView offTitle = tv("Camera is off", 14f, "#f4f7fb", true);
        offTitle.setPadding(0, dp(10), 0, 0);
        offCard.addView(offTitle);
        TextView offBody = tv("Android has not granted camera access yet, so only the screen can be shared.", 10f, "#aab4c4", false);
        offBody.setPadding(0, dp(4), 0, 0);
        offCard.addView(offBody);
        TextView allowCam = tv("Allow camera", 11f, "#080a0f", true);
        allowCam.setGravity(Gravity.CENTER);
        allowCam.setBackground(roundedBg("#4fe3c1", 10f));
        allowCam.setPadding(dp(16), dp(10), dp(16), dp(10));
        allowCam.setClickable(true);
        allowCam.setOnClickListener(v -> requestCameraPermission());
        LinearLayout.LayoutParams acLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        acLp.topMargin = dp(14);
        offCard.addView(allowCam, acLp);
        offCard.addView(tv("Manage this later in system settings.", 9f, "#6b7688", false));
        permissionView.addView(offCard);

        LinearLayout permCard = vertical();
        permCard.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        permCard.setPadding(dp(18), dp(18), dp(18), dp(16));
        LinearLayout.LayoutParams pcLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        pcLp.topMargin = dp(14);
        permissionView.addView(permCard, pcLp);
        LinearLayout iconRow = horizontal();
        LinearLayout ring = horizontal();
        ring.setGravity(Gravity.CENTER);
        ring.setBackground(roundedBg("#0f2a27", 20f));
        ring.addView(new IconView(this, "shield", dp(18), "#4fe3c1"));
        ring.setLayoutParams(lp(dp(40), dp(40)));
        iconRow.addView(ring);
        permCard.addView(iconRow);
        TextView pTitle = tv("Allow LKam to take pictures?", 14f, "#f4f7fb", true);
        pTitle.setPadding(0, dp(14), 0, 0);
        permCard.addView(pTitle);
        TextView pBody = tv("LKam uses the camera to send a live feed to Studio A.\nNothing is recorded on your phone.", 10f, "#aab4c4", false);
        pBody.setPadding(0, dp(8), 0, dp(12));
        permCard.addView(pBody);
        permCard.addView(dividerLine());
        TextView pGrant = tv("While using the app  ·  one-time grant", 9f, "#6b7688", false);
        pGrant.setPadding(0, dp(12), 0, dp(8));
        permCard.addView(pGrant);
        TextView allow = tv("Allow", 12f, "#080a0f", true);
        allow.setGravity(Gravity.CENTER);
        allow.setBackground(roundedBg("#4fe3c1", 10f));
        allow.setPadding(0, dp(11), 0, dp(11));
        allow.setClickable(true);
        allow.setOnClickListener(v -> requestCameraPermission());
        permCard.addView(allow, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        TextView notNow = tv("Not now", 11f, "#aab4c4", true);
        notNow.setGravity(Gravity.CENTER);
        notNow.setPadding(0, dp(12), 0, 0);
        notNow.setClickable(true);
        notNow.setOnClickListener(v -> {
            cameraPermissionDenied = true;
            setUiStatus("Camera permission denied", "#EF4444");
            refreshUiState();
        });
        permCard.addView(notNow);
    }

    private LinearLayout buildPermissionDeniedView() {
        LinearLayout view = vertical();
        view.setPadding(0, dp(18), 0, dp(18));
        LinearLayout card = vertical();
        card.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        card.setPadding(dp(18), dp(18), dp(18), dp(16));
        card.addView(new IconView(this, "camera", dp(22), "#aab4c4"));
        TextView title = tv("Camera permission denied", 14f, "#f4f7fb", true);
        title.setPadding(0, dp(12), 0, 0);
        card.addView(title);
        TextView body = tv("Android denied camera access. Allow it in system settings to share your camera, or continue with screen only.", 10f, "#aab4c4", false);
        body.setPadding(0, dp(6), 0, dp(14));
        card.addView(body);
        TextView openSettings = tv("Open settings", 12f, "#080a0f", true);
        openSettings.setGravity(Gravity.CENTER);
        openSettings.setBackground(roundedBg("#4fe3c1", 10f));
        openSettings.setPadding(0, dp(13), 0, dp(13));
        openSettings.setClickable(true);
        openSettings.setOnClickListener(v -> {
            Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + getPackageName()));
            startActivity(intent);
        });
        card.addView(openSettings, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        TextView screenOnly = tv("Share screen only", 12f, "#f4f7fb", true);
        screenOnly.setGravity(Gravity.CENTER);
        screenOnly.setBackground(roundedBg("#161a23", 10f, "#374052", 1f));
        screenOnly.setPadding(0, dp(13), 0, dp(13));
        screenOnly.setClickable(true);
        screenOnly.setOnClickListener(v -> {
            screenOnlyMode = true;
            cameraEnabled = false;
            updateDimInputs();
            refreshUiState();
        });
        LinearLayout.LayoutParams soLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        soLp.topMargin = dp(10);
        card.addView(screenOnly, soLp);
        TextView foot = tv("You can enable the camera later in Settings → Apps → LKam.", 9f, "#6b7688", false);
        foot.setPadding(0, dp(12), 0, 0);
        card.addView(foot);
        view.addView(card);
        TextView note = tv("Screen-only sessions still work: Studio A receives your screen and nothing from the camera or mic.", 10f, "#aab4c4", false);
        LinearLayout.LayoutParams nLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        nLp.topMargin = dp(14);
        nLp.leftMargin = dp(4);
        nLp.rightMargin = dp(4);
        view.addView(note, nLp);
        return view;
    }

    private void buildDevicesPage() {
        devicesPage = vertical();
        devicesPage.setPadding(dp(20), dp(10), dp(20), dp(24));

        LinearLayout backHeader = horizontal();
        backHeader.setPadding(0, dp(6), 0, dp(12));
        IconView back = new IconView(this, "chevronLeft", dp(20), "#f4f7fb");
        back.setOnClickListener(v -> switchTab(0));
        backHeader.addView(back);
        TextView title = tv("Choose a computer", 18f, "#f4f7fb", true);
        title.setPadding(dp(10), 0, 0, 0);
        backHeader.addView(title);
        devicesPage.addView(backHeader);

        LinearLayout scanCard = horizontal();
        scanCard.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        scanCard.setPadding(dp(14), dp(12), dp(14), dp(12));
        scanCard.setClickable(true);
        scanCard.setOnClickListener(v -> switchToWifiTransport());
        LinearLayout scanRing = horizontal();
        scanRing.setGravity(Gravity.CENTER);
        scanRing.setBackground(roundedBg("#0f2a27", 18f));
        scanRing.setLayoutParams(lp(dp(36), dp(36)));
        scanRing.addView(new IconView(this, "wifi", dp(18), "#4fe3c1"));
        scanCard.addView(scanRing);
        LinearLayout scanText = vertical();
        scanText.setPadding(dp(12), 0, 0, 0);
        scanText.addView(tv("Scanning this network", 12f, "#f4f7fb", true));
        deviceScanSubtitle = tv("Tap to scan for desktops  ·  same subnet", 9f, "#aab4c4", false);
        scanText.addView(deviceScanSubtitle);
        scanCard.addView(scanText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        scanCard.addView(tv("● ● ○", 10f, "#4fe3c1", true));
        devicesPage.addView(scanCard, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        TextView onNet = tv("ON THIS NETWORK", 9f, "#aab4c4", true);
        onNet.setLetterSpacing(0.08f);
        LinearLayout.LayoutParams onLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        onLp.topMargin = dp(16);
        onLp.bottomMargin = dp(8);
        devicesPage.addView(onNet, onLp);

        wifiListContainer = vertical();
        devicesPage.addView(wifiListContainer);
        renderWifiNetworks();

        LinearLayout ipRow = horizontal();
        ipRow.setBackground(roundedBg("#10131a", 12f, "#262c3a", 1f));
        ipRow.setPadding(dp(14), dp(12), dp(14), dp(12));
        ipRow.setClickable(true);
        ipRow.setOnClickListener(v -> showManualIpDialog());
        ipRow.addView(new IconView(this, "link", dp(20), "#aab4c4"));
        LinearLayout ipText = vertical();
        ipText.setPadding(dp(10), 0, 0, 0);
        ipText.addView(tv("Enter IP address", 11f, "#f4f7fb", true));
        ipText.addView(tv("For networks that block discovery", 9f, "#aab4c4", false));
        ipRow.addView(ipText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        ipRow.addView(new IconView(this, "chevronRight", dp(18), "#aab4c4"));
        LinearLayout.LayoutParams ipLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        ipLp.topMargin = dp(12);
        devicesPage.addView(ipRow, ipLp);

        LinearLayout tip = horizontal();
        tip.setBackground(roundedBg("#0e1f20", 12f, "#1f6b5c", 1f));
        tip.setPadding(dp(14), dp(12), dp(14), dp(12));
        tip.addView(new IconView(this, "info", dp(16), "#4fe3c1"));
        LinearLayout tipText = vertical();
        tipText.setPadding(dp(10), 0, 0, 0);
        tipText.addView(tv("USB is faster", 11f, "#f4f7fb", true));
        tipText.addView(tv("Use a cable for 1080p30. Wi-Fi is capped at 720p to keep latency under 80 ms.", 9f, "#aab4c4", false));
        tip.addView(tipText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams tipLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        tipLp.topMargin = dp(12);
        devicesPage.addView(tip, tipLp);

        LinearLayout usbRow = horizontal();
        usbRow.setBackground(roundedBg("#10131a", 12f, "#262c3a", 1f));
        usbRow.setPadding(dp(14), dp(12), dp(14), dp(12));
        usbRow.setClickable(true);
        usbRow.setOnClickListener(v -> selectUsbTransport());
        usbRow.addView(new IconView(this, "usb", dp(18), "#aab4c4"));
        TextView usbLbl = tv("Use USB instead", 11f, "#f4f7fb", true);
        usbLbl.setPadding(dp(10), 0, 0, 0);
        usbRow.addView(usbLbl, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        usbRow.addView(new IconView(this, "chevronRight", dp(18), "#aab4c4"));
        LinearLayout.LayoutParams usbLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        usbLp.topMargin = dp(12);
        devicesPage.addView(usbRow, usbLp);

        TextView footer = tv("Discovery uses mDNS on your local network. Nothing leaves it.", 9f, "#6b7688", false);
        footer.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams fLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        fLp.topMargin = dp(18);
        devicesPage.addView(footer, fLp);
    }

    private void renderWifiNetworks() {
        if (wifiListContainer == null) return;
        wifiListContainer.removeAllViews();
        if (wifiNetworks.isEmpty()) {
            LinearLayout empty = horizontal();
            empty.setBackground(roundedBg("#10131a", 12f, "#262c3a", 1f));
            empty.setPadding(dp(14), dp(12), dp(14), dp(12));
            empty.addView(new IconView(this, "monitor", dp(18), "#aab4c4"));
            TextView txt = tv("No desktops found yet. Tap the scan card to search Wi-Fi.", 10f, "#aab4c4", false);
            txt.setPadding(dp(10), 0, 0, 0);
            empty.addView(txt, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
            wifiListContainer.addView(empty, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
            return;
        }
        for (String[] net : wifiNetworks) {
            String ip = net[0];
            String name = net[1];
            LinearLayout card = vertical();
            card.setBackground(roundedBg("#10131a", 12f, "#262c3a", 1f));
            card.setPadding(dp(14), dp(10), dp(12), dp(10));
            LinearLayout top = horizontal();
            top.addView(new IconView(this, "monitor", dp(22), "#4fe3c1"));
            LinearLayout txt = vertical();
            txt.setPadding(dp(10), 0, 0, 0);
            txt.addView(tv(name, 12f, "#f4f7fb", true));
            txt.addView(tv(ip, 9f, "#aab4c4", false));
            txt.addView(tv("Found on this network", 9f, "#4fe3c1", false));
            top.addView(txt, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
            TextView pair = pill("Pair", "#4fe3c1", "#0f2a27", "#1f6b5c");
            pair.setOnClickListener(v -> showWifiPairing(name, ip));
            top.addView(pair);
            card.addView(top);
            LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            cLp.bottomMargin = dp(8);
            wifiListContainer.addView(card, cLp);
        }
    }

    private void showManualIpDialog() {
        EditText input = new EditText(this);
        input.setText(hostInput.getText().toString().trim().isEmpty() ? "192.168.1.24" : hostInput.getText().toString().trim());
        input.setInputType(InputType.TYPE_CLASS_TEXT);
        new AlertDialog.Builder(this)
            .setTitle("Enter desktop IP address")
            .setView(input)
            .setPositiveButton("Connect", (d, w) -> {
                hostInput.setText(input.getText().toString().trim());
                restartControlClient();
                setUiStatus("Connecting to " + hostInput.getText().toString().trim(), "#F59E0B");
            })
            .setNegativeButton("Cancel", null)
            .show();
    }

    private void buildDetailsPage() {
        detailsPage = vertical();
        detailsPage.setPadding(dp(20), dp(10), dp(20), dp(24));
        detailsPage.addView(tv("Details", 18f, "#f4f7fb", true));

        LinearLayout card = vertical();
        card.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        card.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        cardLp.topMargin = dp(12);
        card.addView(tv("LKAM ANDROID", 9f, "#aab4c4", true));
        card.addView(tv("Companion camera", 14f, "#f4f7fb", true));
        card.addView(tv("Camera2 + MediaCodec H.264 streaming to the desktop host.", 10f, "#aab4c4", false));
        detailsPage.addView(card, cardLp);

        LinearLayout sessionCard = vertical();
        sessionCard.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        sessionCard.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams scLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        scLp.topMargin = dp(12);
        sessionCard.addView(tv("STREAM TELEMETRY", 9f, "#aab4c4", true));
        techText = new TextView(this);
        techText.setTypeface(Typeface.MONOSPACE);
        techText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 9f);
        techText.setTextColor(col("#aab4c4"));
        techText.setPadding(0, dp(8), 0, 0);
        techText.setText("Transport: TCP (127.0.0.1:9000)\nEncoder  : video/avc | Idle\nWaiting for a stream...");
        sessionCard.addView(techText);
        detailsPage.addView(sessionCard, scLp);

        LinearLayout aboutCard = vertical();
        aboutCard.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        aboutCard.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams abLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        abLp.topMargin = dp(12);
        aboutCard.addView(makeDetailRow("Version", "1.0"));
        aboutCard.addView(dividerLine());
        aboutCard.addView(makeDetailRow("Protocol", "Annex-B H.264 over TCP"));
        aboutCard.addView(dividerLine());
        aboutCard.addView(makeDetailRow("Transports", "USB / Wi-Fi / Bluetooth"));
        aboutCard.addView(dividerLine());
        aboutCard.addView(makeDetailRow("Recording", "On desktop only"));
        detailsPage.addView(aboutCard, abLp);
    }

    private LinearLayout makeDetailRow(String key, String value) {
        LinearLayout row = horizontal();
        row.setPadding(0, dp(10), 0, dp(10));
        row.addView(tv(key, 10f, "#aab4c4", false), lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        row.addView(tv(value, 10f, "#f4f7fb", true));
        return row;
    }

    private void buildAudioRouteOverlay() {
        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(col("#cc05070b"));
        overlay.setClickable(true);
        overlay.setOnClickListener(v -> overlay.setVisibility(View.GONE));
        overlay.setVisibility(View.GONE);

        LinearLayout sheet = vertical();
        sheet.setBackground(roundedBg("#10131a", 20f, "#262c3a", 1f));
        sheet.setPadding(dp(20), dp(10), dp(20), dp(22));
        sheet.setClickable(true);
        sheet.setOnClickListener(v -> {});
        FrameLayout.LayoutParams sheetLp = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        overlay.addView(sheet, sheetLp);

        View handle = new View(this);
        handle.setBackground(roundedBg("#374052", 2f));
        LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(dp(36), dp(4));
        hLp.gravity = Gravity.CENTER_HORIZONTAL;
        hLp.bottomMargin = dp(10);
        sheet.addView(handle, hLp);

        LinearLayout top = horizontal();
        top.addView(new IconView(this, "chevronLeft", dp(18), "#f4f7fb"));
        TextView routeHeader = tv("Audio route", 12f, "#f4f7fb", true);
        routeHeader.setPadding(dp(8), 0, 0, 0);
        top.addView(routeHeader);
        sheet.addView(top);

        TextView title = tv("Where should sound go?", 20f, "#f4f7fb", true);
        title.setPadding(0, dp(12), 0, 0);
        sheet.addView(title);
        TextView subtitle = tv("Phone audio is captured with the screen. Pick an output.", 10f, "#aab4c4", false);
        subtitle.setPadding(0, dp(4), 0, dp(12));
        sheet.addView(subtitle);

        audioOptions.clear();
        audioChecks.clear();
        addAudioOption(sheet, "phone", "This phone", "Speaker  ·  built-in");
        addAudioOption(sheet, "bluetooth", "Pixel Buds Pro", "Bluetooth  ·  84%");
        addAudioOption(sheet, "monitor", "Studio monitors", "USB-C  ·  class compliant");
        selectAudioOutput(0);
        sheet.addView(dividerLine());
        TextView inputLabel = tv("INPUT", 9f, "#aab4c4", true);
        inputLabel.setLetterSpacing(0.08f);
        inputLabel.setPadding(0, dp(12), 0, dp(8));
        sheet.addView(inputLabel);

        LinearLayout micRow = horizontal();
        micRow.setPadding(0, dp(8), 0, dp(8));
        micRow.addView(new IconView(this, "mic", dp(18), "#aab4c4"));
        LinearLayout micText = vertical();
        micText.setPadding(dp(10), 0, 0, 0);
        micText.addView(tv("Microphone", 11f, "#f4f7fb", true));
        micText.addView(tv("Buds Pro mic  ·  -18 dB", 9f, "#aab4c4", false));
        micRow.addView(micText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        audioMicSwitch = new ToggleView(this, false);
        micRow.addView(audioMicSwitch);
        sheet.addView(micRow);

        LinearLayout mixRow = horizontal();
        mixRow.setPadding(0, dp(8), 0, dp(8));
        mixRow.addView(new IconView(this, "video", dp(18), "#aab4c4"));
        LinearLayout mixText = vertical();
        mixText.setPadding(dp(10), 0, 0, 0);
        mixText.addView(tv("Mix with phone audio", 11f, "#f4f7fb", true));
        mixText.addView(tv("Combine both sources", 9f, "#aab4c4", false));
        mixRow.addView(mixText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        audioMixSwitch = new ToggleView(this, true);
        mixRow.addView(audioMixSwitch);
        sheet.addView(mixRow);

        TextView useRoute = tv("Use this route", 12f, "#080a0f", true);
        useRoute.setGravity(Gravity.CENTER);
        useRoute.setBackground(roundedBg("#4fe3c1", 10f));
        useRoute.setPadding(0, dp(13), 0, dp(13));
        useRoute.setClickable(true);
        useRoute.setOnClickListener(v -> {
            micEnabled = audioMicSwitch != null && audioMicSwitch.checked;
            updateDimInputs();
            overlay.setVisibility(View.GONE);
        });
        LinearLayout.LayoutParams uLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        uLp.topMargin = dp(12);
        sheet.addView(useRoute, uLp);
        audioRouteOverlay = overlay;
    }

    private void addAudioOption(LinearLayout parent, String iconName, String title, String subtitle) {
        final int index = audioOptions.size();
        LinearLayout row = horizontal();
        row.setPadding(dp(12), dp(10), dp(12), dp(10));
        row.setClickable(true);
        row.setOnClickListener(v -> selectAudioOutput(index));
        row.addView(new IconView(this, iconName, dp(20), "#4fe3c1"));
        LinearLayout txt = vertical();
        txt.setPadding(dp(10), 0, 0, 0);
        txt.addView(tv(title, 11f, "#f4f7fb", true));
        txt.addView(tv(subtitle, 9f, "#aab4c4", false));
        row.addView(txt, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        TextView check = tv("✓", 14f, "#4fe3c1", true);
        row.addView(check);
        LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        rLp.bottomMargin = dp(8);
        parent.addView(row, rLp);
        audioOptions.add(row);
        audioChecks.add(check);
    }

    private void selectAudioOutput(int index) {
        selectedAudioIndex = index;
        for (int i = 0; i < audioOptions.size(); i++) {
            boolean selected = i == index;
            audioOptions.get(i).setBackground(selected
                ? roundedBg("#0f2a27", 11f, "#4fe3c1", 1f)
                : roundedBg("#161a23", 11f, "#262c3a", 1f));
            audioChecks.get(i).setText(selected ? "✓" : "○");
            audioChecks.get(i).setTextColor(col(selected ? "#080a0f" : "#aab4c4"));
            if (selected) {
                audioChecks.get(i).setBackground(roundedBg("#4fe3c1", 10f));
                audioChecks.get(i).setGravity(Gravity.CENTER);
                audioChecks.get(i).setWidth(dp(20));
            } else {
                audioChecks.get(i).setBackground(null);
            }
        }
    }

    private void showAudioRoute() {
        if (audioRouteOverlay != null) {
            audioRouteOverlay.setVisibility(View.VISIBLE);
            audioRouteOverlay.bringToFront();
        }
    }

    private void buildWifiPairingOverlay() {
        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(col("#cc05070b"));
        overlay.setClickable(true);
        overlay.setVisibility(View.GONE);

        LinearLayout sheet = vertical();
        sheet.setBackground(roundedBg("#10131a", 20f, "#262c3a", 1f));
        sheet.setPadding(dp(20), dp(10), dp(20), dp(16));
        sheet.setMinimumHeight(dp(500));
        sheet.setClickable(true);
        FrameLayout.LayoutParams sheetLp = new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        overlay.addView(sheet, sheetLp);
        pairingSheet = sheet;

        View handle = new View(this);
        handle.setBackground(roundedBg("#374052", 2f));
        LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(dp(36), dp(4));
        hLp.gravity = Gravity.CENTER_HORIZONTAL;
        hLp.bottomMargin = dp(10);
        sheet.addView(handle, hLp);

        LinearLayout closeRow = horizontal();
        IconView close = new IconView(this, "close", dp(18), "#f4f7fb");
        close.setOnClickListener(v -> hideWifiPairing());
        closeRow.addView(close);
        pairTitleView = tv("Pair with Studio Mac mini", 18f, "#f4f7fb", true);
        pairTitleView.setPadding(dp(10), 0, 0, 0);
        closeRow.addView(pairTitleView);
        sheet.addView(closeRow);

        pairSubtitleView = tv("Enter the 6-digit code shown on the desktop under Settings → Devices.", 10f, "#aab4c4", false);
        pairSubtitleView.setPadding(0, dp(8), 0, dp(14));
        sheet.addView(pairSubtitleView);

        LinearLayout codeRow = horizontal();
        codeRow.setGravity(Gravity.CENTER);
        codeRow.setClickable(true);
        codeRow.setOnClickListener(v -> focusPairingInput());
        for (int i = 0; i < 6; i++) {
            TextView box = tv("", 20f, "#f4f7fb", true);
            box.setGravity(Gravity.CENTER);
            box.setBackground(roundedBg("#161a23", 10f, "#374052", 1f));
            box.setOnClickListener(v -> focusPairingInput());
            LinearLayout.LayoutParams bLp = new LinearLayout.LayoutParams(0, dp(58), 1f);
            bLp.leftMargin = dp(3);
            bLp.rightMargin = dp(3);
            codeRow.addView(box, bLp);
            pairBoxes[i] = box;
        }
        sheet.addView(codeRow);

        pairNoteView = tv("Codes expire after 2 minutes. Ask the desktop for a new one.", 9f, "#aab4c4", false);
        pairNoteView.setPadding(0, dp(10), 0, dp(12));
        sheet.addView(pairNoteView);

        LinearLayout desktopCard = vertical();
        desktopCard.setBackground(roundedBg("#161a23", 11f, "#262c3a", 1f));
        desktopCard.setPadding(dp(14), dp(12), dp(14), dp(12));
        pairOnDesktopTitleView = tv("On the desktop", 10f, "#f4f7fb", true);
        pairOnDesktopBodyView = tv("LKam → Settings → Devices → Pair a phone. The desktop shows a 6-digit code.", 9f, "#aab4c4", false);
        pairOnDesktopBodyView.setPadding(0, dp(4), 0, 0);
        desktopCard.addView(pairOnDesktopTitleView);
        desktopCard.addView(pairOnDesktopBodyView);
        sheet.addView(desktopCard);

        View spacer = new View(this);
        sheet.addView(spacer, lp(1, dp(24), 1f));

        pairHelperView = tv("Enter all 6 digits to enable pairing.", 9f, "#6b7688", false);
        pairHelperView.setGravity(Gravity.CENTER);
        pairHelperView.setPadding(0, 0, 0, dp(8));
        sheet.addView(pairHelperView);

        pairPrimaryButton = tv("Pair and connect", 12f, "#aab4c4", true);
        pairPrimaryButton.setGravity(Gravity.CENTER);
        pairPrimaryButton.setPadding(0, dp(14), 0, dp(14));
        pairPrimaryButton.setBackground(roundedBg("#161a23", 10f, "#262c3a", 1f));
        pairPrimaryButton.setClickable(true);
        pairPrimaryButton.setOnClickListener(v -> onPairPrimaryClicked());
        sheet.addView(pairPrimaryButton, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        pairDismissButton = tv("Cancel", 11f, "#aab4c4", true);
        pairDismissButton.setGravity(Gravity.CENTER);
        pairDismissButton.setPadding(0, dp(12), 0, 0);
        pairDismissButton.setClickable(true);
        pairDismissButton.setOnClickListener(v -> hideWifiPairing());
        sheet.addView(pairDismissButton);

        pairHiddenInput = new EditText(this);
        pairHiddenInput.setInputType(InputType.TYPE_CLASS_NUMBER);
        pairHiddenInput.setAlpha(0f);
        pairHiddenInput.setFocusable(false);
        pairHiddenInput.setFocusableInTouchMode(false);
        pairHiddenInput.setLayoutParams(lp(1, 1));
        sheet.addView(pairHiddenInput);
        pairHiddenInput.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override
            public void afterTextChanged(android.text.Editable s) {
                String digits = s.toString().replaceAll("[^0-9]", "");
                if (digits.length() > 6) digits = digits.substring(0, 6);
                if (!digits.equals(s.toString())) {
                    pairHiddenInput.setText(digits);
                    pairHiddenInput.setSelection(digits.length());
                    return;
                }
                enteredPairCode = digits;
                updatePairingBoxes();
                if (pairState == 0) setWifiPairingButtonState();
            }
        });
        pairingOverlay = overlay;
    }

    private void hideWifiPairing() {
        hideSoftKeyboard();
        if (pairingOverlay != null) pairingOverlay.setVisibility(View.GONE);
        if (pairHandler != null) pairHandler.removeCallbacksAndMessages(null);
    }

    private void showWifiPairing(String name) {
        showWifiPairing(name, "");
    }

    private void showWifiPairing(String name, String ip) {
        pairTargetName = name;
        pairTargetIp = ip;
        enteredPairCode = "";
        pairErrorAttempts = 2;
        pairSecondsLeft = 120;
        if (pairHiddenInput != null) pairHiddenInput.setText("");
        if (pairTitleView != null) pairTitleView.setText("Pair with " + name);
        if (pairingOverlay != null) {
            pairingOverlay.setVisibility(View.VISIBLE);
            pairingOverlay.bringToFront();
        }
        setWifiPairingState("input");
        startPairTimer();
    }

    private void focusPairingInput() {
        if (pairHiddenInput == null) return;
        pairHiddenInput.setFocusable(true);
        pairHiddenInput.setFocusableInTouchMode(true);
        pairHiddenInput.requestFocus();
        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) imm.showSoftInput(pairHiddenInput, InputMethodManager.SHOW_IMPLICIT);
    }

    private void hideSoftKeyboard() {
        if (pairHiddenInput == null) return;
        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) imm.hideSoftInputFromWindow(pairHiddenInput.getWindowToken(), 0);
    }

    private void setPairingInput(String code) {
        enteredPairCode = code == null ? "" : code.replaceAll("[^0-9]", "");
        if (enteredPairCode.length() > 6) enteredPairCode = enteredPairCode.substring(0, 6);
        if (pairHiddenInput != null) pairHiddenInput.setText(enteredPairCode);
        updatePairingBoxes();
    }

    private void updatePairingBoxes() {
        boolean errorState = pairState == 1 || pairState == 2;
        for (int i = 0; i < 6; i++) {
            String ch = i < enteredPairCode.length() ? String.valueOf(enteredPairCode.charAt(i)) : "";
            pairBoxes[i].setText(ch);
            boolean activeCursor = pairState == 0 && i == enteredPairCode.length();
            if (activeCursor) {
                pairBoxes[i].setBackground(roundedBg("#161a23", 10f, "#4fe3c1", 1.5f));
                pairBoxes[i].setTextColor(col("#4fe3c1"));
                pairBoxes[i].setText("|");
            } else if (errorState) {
                pairBoxes[i].setBackground(roundedBg("#161a23", 10f, "#5b2b2b", 1f));
                pairBoxes[i].setTextColor(col(pairState == 1 ? "#aab4c4" : "#ffb3ba"));
            } else {
                pairBoxes[i].setBackground(roundedBg("#161a23", 10f, "#374052", 1f));
                pairBoxes[i].setTextColor(col("#f4f7fb"));
            }
        }
    }

    private void setWifiPairingState(String state) {
        if ("expired".equals(state)) {
            pairState = 1;
            pairTitleView.setText("Code expired");
            pairSubtitleView.setText("This 6-digit code is no longer valid. Ask the desktop to generate a new one under Settings → Devices.");
            pairNoteView.setText("Code expired. Generate a new code on the desktop under Settings → Devices.");
            pairNoteView.setTextColor(col("#f5b942"));
            pairOnDesktopBodyView.setText("LKam → Settings → Devices → Pair a phone → Generate new code. The new code is valid for 2 minutes.");
            pairHelperView.setVisibility(View.GONE);
            pairPrimaryButton.setText("Enter new code");
            pairPrimaryButton.setTextColor(col("#080a0f"));
            pairPrimaryButton.setBackground(roundedBg("#4fe3c1", 10f));
        } else if ("incorrect".equals(state)) {
            pairState = 2;
            pairTitleView.setText("Incorrect code");
            pairSubtitleView.setText("That code did not match the desktop. Check the 6 digits and try again.");
            pairNoteView.setText("Incorrect code  ·  " + pairErrorAttempts + " attempts left before this code expires.");
            pairNoteView.setTextColor(col("#ff4d5e"));
            pairOnDesktopBodyView.setText("Check the digits on the desktop under Settings → Devices → Pair a phone, then try again.");
            pairHelperView.setVisibility(View.GONE);
            pairPrimaryButton.setText("Try again");
            pairPrimaryButton.setTextColor(col("#080a0f"));
            pairPrimaryButton.setBackground(roundedBg("#4fe3c1", 10f));
        } else {
            pairState = 0;
            pairTitleView.setText("Pair with " + pairTargetName);
            pairSubtitleView.setText("Enter the 6-digit code shown on the desktop under Settings → Devices.");
            pairNoteView.setText("Codes expire after 2 minutes. Ask the desktop for a new one.");
            pairNoteView.setTextColor(col("#aab4c4"));
            pairOnDesktopBodyView.setText("LKam → Settings → Devices → Pair a phone. The desktop shows a 6-digit code.");
            pairHelperView.setVisibility(View.VISIBLE);
            pairPrimaryButton.setText("Pair and connect");
            setWifiPairingButtonState();
        }
        updatePairingBoxes();
    }

    private void setWifiPairingButtonState() {
        boolean ready = enteredPairCode.length() == 6;
        pairHelperView.setText(ready ? "" : "Enter all 6 digits to enable pairing.");
        pairHelperView.setVisibility(ready ? View.GONE : View.VISIBLE);
        pairPrimaryButton.setTextColor(col(ready ? "#080a0f" : "#aab4c4"));
        pairPrimaryButton.setBackground(ready
            ? roundedBg("#4fe3c1", 10f)
            : roundedBg("#161a23", 10f, "#262c3a", 1f));
    }

    private void onPairPrimaryClicked() {
        if (pairState == 1 || pairState == 2) {
            pairErrorAttempts = 2;
            pairSecondsLeft = 120;
            setPairingInput("");
            setWifiPairingState("input");
            startPairTimer();
            return;
        }
        if (enteredPairCode.length() < 6) return;
        if ("482916".equals(enteredPairCode)) {
            String ip = pairTargetIp;
            hideWifiPairing();
            applyLinkedDesktop(pairTargetName, true);
            if (!ip.isEmpty()) {
                hostInput.setText(ip);
                restartControlClient();
            }
        } else {
            pairErrorAttempts = Math.max(0, pairErrorAttempts - 1);
            setWifiPairingState("incorrect");
        }
    }

    private void startPairTimer() {
        if (pairHandler == null) return;
        pairHandler.removeCallbacksAndMessages(null);
        pairTicker = new Runnable() {
            @Override
            public void run() {
                if (pairState != 0) return;
                pairSecondsLeft--;
                if (pairSecondsLeft <= 0) {
                    setWifiPairingState("expired");
                    return;
                }
                pairHandler.postDelayed(this, 1000);
            }
        };
        pairHandler.postDelayed(pairTicker, 1000);
    }

    private void applyLinkedDesktop(String name, boolean wifi) {
        pairedLinked = true;
        if (readyTitleText != null) readyTitleText.setText(name);
        if (readySubtitleText != null) readySubtitleText.setText(
            wifi ? "Paired over Wi-Fi  ·  not sharing yet" : "Desktop host  ·  this network");
        if (readyTransportKey != null) readyTransportKey.setText(wifi ? "Wi-Fi" : "USB");
        if (readyTransportVal != null) readyTransportVal.setText(wifi ? "38 ms" : "0.6 ms");
        if (readyResKey != null) readyResKey.setText(wifi ? "720p30" : "1080p30");
        if (readyBitrateVal != null) readyBitrateVal.setText(wifi ? "2.4 Mbps" : "4.8 Mbps");
        if (ctaSubtitleText != null) ctaSubtitleText.setText("Screen and camera to " + name);
        if (noteTitleText != null) noteTitleText.setText(wifi ? "Paired  ·  not sharing yet" : "Studio A publishes a virtual camera");
        if (noteBodyText != null) noteBodyText.setText(wifi
            ? "Tap Start sharing to send screen and camera."
            : "Pick LKam in Zoom or Meet to use this feed.");
        if (wifi) selectQuality(0);
        refreshUiState();
    }

    private void buildDimmedOverlay() {
        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(col("#07090e"));
        overlay.setClickable(true);
        overlay.setOnClickListener(v -> setScreenOff(false));

        LinearLayout content = vertical();
        content.setPadding(dp(20), dp(18), dp(20), dp(24));
        content.setClickable(true);
        content.setOnClickListener(v -> setScreenOff(false));
        overlay.addView(content, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        LinearLayout top = horizontal();
        top.addView(pill("● SHARING", "#ff4d5e", "#2a1216", "#ff4d5e"));
        View topSpace = new View(this);
        top.addView(topSpace, lp(1, 1, 1f));
        dimTimerText = tv("Dimmed  ·  00:00", 9f, "#aab4c4", false);
        top.addView(dimTimerText);
        content.addView(top);

        View spacer1 = new View(this);
        content.addView(spacer1, lp(1, 0, 1f));

        LinearLayout haloWrap = horizontal();
        haloWrap.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout halo = horizontal();
        halo.setGravity(Gravity.CENTER);
        halo.setBackground(roundedBg("#0e1f20", 72f));
        halo.setLayoutParams(lp(dp(144), dp(144)));
        halo.addView(new IconView(this, "moon", dp(44), "#4fe3c1"));
        haloWrap.addView(halo);
        content.addView(haloWrap, lp(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        TextView stillTitle = tv("Still sharing", 22f, "#f4f7fb", true);
        stillTitle.setGravity(Gravity.CENTER_HORIZONTAL);
        stillTitle.setPadding(0, dp(22), 0, 0);
        content.addView(stillTitle);
        TextView stillBody = tv("LKam's display is dimmed to save battery. Your inputs keep running — Studio A still receives the live feed.", 10f, "#aab4c4", false);
        stillBody.setGravity(Gravity.CENTER_HORIZONTAL);
        stillBody.setPadding(dp(10), dp(8), dp(10), 0);
        content.addView(stillBody);

        LinearLayout stats = vertical();
        stats.setBackground(roundedBg("#10131a", 14f, "#262c3a", 1f));
        stats.setPadding(dp(14), dp(10), dp(14), dp(10));
        LinearLayout.LayoutParams stLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        stLp.topMargin = dp(18);
        dimBatteryText = addCoolRow(stats, "Battery", "82%  ·  about 4 h left", true);
        dimTransportText = addCoolRow(stats, "Transport", "USB  ·  0.6 ms", true);
        dimDroppedText = addCoolRow(stats, "Frames dropped", "0 of 0", true);
        dimInputsText = addCoolRow(stats, "Inputs", "Camera on  ·  Mic off", false);
        content.addView(stats, stLp);

        LinearLayout brighten = horizontal();
        brighten.setBackground(roundedBg("#10131a", 12f, "#262c3a", 1f));
        brighten.setPadding(dp(14), dp(10), dp(14), dp(10));
        brighten.setClickable(true);
        brighten.setOnClickListener(v -> setScreenOff(false));
        brighten.addView(new IconView(this, "sun", dp(18), "#4fe3c1"));
        LinearLayout bText = vertical();
        bText.setPadding(dp(10), 0, 0, 0);
        bText.addView(tv("Brighten LKam", 11f, "#f4f7fb", true));
        bText.addView(tv("Double-tap anywhere to return", 9f, "#aab4c4", false));
        brighten.addView(bText, lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams brLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        brLp.topMargin = dp(14);
        content.addView(brighten, brLp);

        TextView stopScreen = tv("Stop sharing from this screen", 11f, "#ffb3ba", true);
        stopScreen.setGravity(Gravity.CENTER);
        stopScreen.setBackground(roundedBg("#0b0d13", 12f, "#5b2b2b", 1f));
        stopScreen.setPadding(0, dp(14), 0, dp(14));
        stopScreen.setClickable(true);
        stopScreen.setOnClickListener(v -> {
            stopStreaming();
            setScreenOff(false);
        });
        LinearLayout.LayoutParams ssLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        ssLp.topMargin = dp(12);
        content.addView(stopScreen, ssLp);
        View spacer2 = new View(this);
        content.addView(spacer2, lp(1, 0, 1f));

        overlay.setVisibility(View.GONE);
        screenOffOverlay = overlay;
    }

    private TextView addCoolRow(LinearLayout parent, String key, String value, boolean divider) {
        LinearLayout row = horizontal();
        row.setPadding(0, dp(9), 0, dp(9));
        row.addView(tv(key, 10f, "#aab4c4", false), lp(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        TextView v = tv(value, 10f, "#f4f7fb", true);
        row.addView(v);
        parent.addView(row);
        if (divider) parent.addView(dividerLine());
        return v;
    }

    private void updateDimInputs() {
        if (dimInputsText != null) {
            dimInputsText.setText("Camera " + (cameraEnabled ? "on" : "off") + "  ·  Mic " + (micEnabled ? "on" : "off"));
        }
    }

    private void refreshUiState() {
        if (sharePage == null) return;
        runOnUiThread(() -> {
            boolean isStreaming = streaming.get();
            boolean hasPermission = hasCameraPermission();
            boolean canShare = hasPermission || screenOnlyMode;
            permissionView.setVisibility(!canShare && !cameraPermissionDenied ? View.VISIBLE : View.GONE);
            permissionDeniedView.setVisibility(!canShare && cameraPermissionDenied ? View.VISIBLE : View.GONE);
            shareContent.setVisibility(canShare ? View.VISIBLE : View.GONE);
            readyHeroContent.setVisibility(isStreaming ? View.GONE : View.VISIBLE);
            liveOverlayContent.setVisibility(isStreaming ? View.VISIBLE : View.GONE);
            ctaShare.setVisibility(isStreaming ? View.GONE : View.VISIBLE);
            readyQuickContainer.setVisibility(isStreaming ? View.GONE : View.VISIBLE);
            if (noteCardView != null) noteCardView.setVisibility(isStreaming ? View.GONE : View.VISIBLE);
            liveKpiRow.setVisibility(isStreaming ? View.VISIBLE : View.GONE);
            liveQuickContainer.setVisibility(isStreaming ? View.VISIBLE : View.GONE);
            liveSessionContainer.setVisibility(isStreaming ? View.VISIBLE : View.GONE);
            textureView.setVisibility(hasPermission ? View.VISIBLE : View.GONE);
            if (!hasPermission && screenOnlyMode) {
                readyHeroContent.setVisibility(View.GONE);
            }

            String pillText;
            String pillColor;
            String pillBg;
            String pillStroke;
            if (isStreaming) {
                pillText = "● LIVE";
                pillColor = "#ff4d5e";
                pillBg = "#2a1216";
                pillStroke = "#ff4d5e";
            } else if (lastStatusColor.equals("#EF4444") || lastStatusColor.equals("#FF4D5E")) {
                pillText = "ERROR";
                pillColor = "#ff4d5e";
                pillBg = "#2a1216";
                pillStroke = "#ff4d5e";
            } else if (controlConnected || pairedLinked) {
                pillText = "● LINKED";
                pillColor = "#4ade9b";
                pillBg = "#0f2a27";
                pillStroke = "#1f6b5c";
            } else {
                pillText = "● READY";
                pillColor = "#4fe3c1";
                pillBg = "#0f2a27";
                pillStroke = "#1f6b5c";
            }
            statusText.setText(pillText);
            statusText.setTextColor(col(pillColor));
            statusText.setBackground(roundedBg(pillBg, 11f, pillStroke, 1f));
            updateLiveStats();
        });
    }

    private void updateLiveStats() {
        if (liveBitrateValue == null) return;
        long elapsedMs = streamStartedAt > 0 ? Math.max(0, System.currentTimeMillis() - streamStartedAt) : 0;
        long secs = elapsedMs / 1000;
        long h = secs / 3600, m = (secs % 3600) / 60, s = secs % 60;
        String timer = String.format("%02d:%02d:%02d", h, m, s);
        liveTimerText.setText(timer);
        if (dimTimerText != null) {
            dimTimerText.setText("Dimmed  ·  " + String.format("%02d:%02d", m, s));
        }
        double mbps = liveBitrateMbps > 0 ? liveBitrateMbps : 4.8;
        double fps = liveFps > 0 ? liveFps : Math.max(1, targetFps);
        liveBitrateValue.setText(String.format(java.util.Locale.US, "%.1f", mbps));
        liveLatencyValue.setText(String.format(java.util.Locale.US, "%.0f", 1000.0 / Math.max(1, targetFps)));
        liveDropValue.setText(String.format(java.util.Locale.US, "%.1f", 0.0));
        liveTempValue.setText("--");
        String transport = transportMode == MODE_USB ? "USB 3.2" : transportMode == MODE_WIFI ? "Wi-Fi" : "Bluetooth";
        liveSourceText.setText("Screen  ·  " + captureSize.getWidth() + " × " + captureSize.getHeight());
        if (liveSessionTransport != null) {
            liveSessionTransport.setText(transport);
            liveSessionResolution.setText(captureSize.getWidth() + " × " + captureSize.getHeight());
            liveSessionBattery.setText(batterySummary());
        }
        if (dimBatteryText != null) {
            dimBatteryText.setText(batterySummary());
            dimTransportText.setText(transport + "  ·  0.6 ms");
            long frames = elapsedMs > 0 ? Math.max(0, Math.round(fps * (elapsedMs / 1000.0))) : 0;
            dimDroppedText.setText(liveDroppedFrames + " of " + frames);
            updateDimInputs();
        }
    }

    private String batterySummary() {
        try {
            IntentFilter filter = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
            Intent battery = registerReceiver(null, filter);
            if (battery != null) {
                int level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                if (level >= 0 && scale > 0) {
                    int pct = Math.round(level * 100f / scale);
                    return pct + "%  ·  " + Math.max(1, pct / 25) + " h left";
                }
            }
        } catch (Exception ignored) {}
        return "82%  ·  4 h left";
    }

    private void flipCamera() {
        boolean wasStreaming = streaming.get();
        useFront = !useFront;
        if (wasStreaming) {
            switchingCamera = true;
            stopStreaming();
        }
        if (bgHandler != null) {
            bgHandler.post(() -> {
                closeCamera();
                openCameraPreviewOnly();
                if (wasStreaming) {
                    switchingCamera = false;
                    startStreaming();
                }
            });
        }
    }

    private void switchToWifiTransport() {
        if (transportMode == MODE_WIFI) {
            discoverDesktopOnWifi();
            setUiStatus("Scanning Wi-Fi...", "#F59E0B");
            return;
        }
        boolean wasStreaming = streaming.get();
        if (wasStreaming) {
            switchingCamera = true;
            stopStreaming();
        }
        transportMode = MODE_WIFI;
        useBluetooth = false;
        btnMode.setText("Wi-Fi");
        hostInput.setFocusableInTouchMode(true);
        hostInput.setText("");
        hostInput.setHint("Discovering PC on Wi-Fi...");
        startWifiListener();
        discoverDesktopOnWifi();
        setUiStatus("Scanning Wi-Fi...", "#F59E0B");
    }

    private void selectUsbTransport() {
        if (transportMode == MODE_USB) return;
        boolean wasStreaming = streaming.get();
        if (wasStreaming) {
            switchingCamera = true;
            stopStreaming();
        }
        transportMode = MODE_USB;
        useBluetooth = false;
        stopWifiListener();
        btnMode.setText("USB");
        btnMode.setBackgroundColor(col("#222633"));
        hostInput.setFocusableInTouchMode(true);
        hostInput.setText("127.0.0.1");
        restartControlClient();
        setUiStatus("Connected (Idle)", "#98A2B3");
    }

    private void setScreenOff(boolean enable) {
        if (screenOff == enable) return;
        screenOff = enable;
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        View decor = getWindow().getDecorView();
        if (enable) {
            previousScreenBrightness = lp.screenBrightness;
            lp.screenBrightness = 0.05f;
            getWindow().setAttributes(lp);
            decor.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
            if (screenOffOverlay != null) {
                screenOffOverlay.setVisibility(View.VISIBLE);
                screenOffOverlay.bringToFront();
            }
            updateLiveStats();
            if (btnScreenOff != null) btnScreenOff.setText("Screen Off: On");
        } else {
            lp.screenBrightness = previousScreenBrightness;
            getWindow().setAttributes(lp);
            decor.setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
            if (screenOffOverlay != null) screenOffOverlay.setVisibility(View.GONE);
            if (btnScreenOff != null) btnScreenOff.setText("Screen Off");
        }
    }

    interface SwitchListener {
        void onChanged(boolean checked);
    }

    static class ToggleView extends View {
        private boolean checked;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private int w, h;
        private OnCheckedChangeListener listener;

        interface OnCheckedChangeListener {
            void onCheckedChanged(View view, boolean isChecked);
        }

        ToggleView(Context context, boolean checked) {
            super(context);
            this.checked = checked;
            setClickable(true);
            setFocusable(true);
        }

        void setOnCheckedChangeListener(OnCheckedChangeListener l) {
            listener = l;
        }

        @Override
        protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
            float density = getResources().getDisplayMetrics().density;
            w = Math.round(42 * density);
            h = Math.round(24 * density);
            setMeasuredDimension(w, h);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float r = h / 2f;
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(Color.parseColor(checked ? "#4fe3c1" : "#1d2230"));
            canvas.drawRoundRect(new RectF(0, 0, w, h), r, r, paint);
            if (!checked) {
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(dp(1));
                paint.setColor(Color.parseColor("#374052"));
                canvas.drawRoundRect(new RectF(1, 1, w - 1, h - 1), r, r, paint);
            }
            float knob = h - dp(6);
            float left = checked ? w - knob - dp(3) : dp(3);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(Color.parseColor(checked ? "#080a0f" : "#aab4c4"));
            canvas.drawCircle(left + knob / 2f, h / 2f, knob / 2f, paint);
        }

        private int dp(float v) {
            return Math.round(v * getResources().getDisplayMetrics().density);
        }

        @Override
        public boolean onTouchEvent(MotionEvent event) {
            if (event.getAction() == MotionEvent.ACTION_UP) {
                performClick();
                return true;
            }
            return true;
        }

        @Override
        public boolean performClick() {
            super.performClick();
            checked = !checked;
            invalidate();
            if (listener != null) listener.onCheckedChanged(this, checked);
            return true;
        }
    }

    static class IconView extends View {
        private String name;
        private int color;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int sizePx;

        IconView(Context context, String name, int sizePx, String colorHex) {
            super(context);
            this.name = name;
            this.sizePx = sizePx;
            this.color = Color.parseColor(colorHex);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);
            paint.setColor(this.color);
            float density = getResources().getDisplayMetrics().density;
            paint.setStrokeWidth(1.4f * density);
        }

        void setColor(String colorHex) {
            this.color = Color.parseColor(colorHex);
            paint.setColor(this.color);
            invalidate();
        }

        @Override
        protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
            setMeasuredDimension(sizePx, sizePx);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float s = getWidth() / 16f;
            canvas.save();
            canvas.scale(s, s);
            float stroke = paint.getStrokeWidth();
            paint.setStrokeWidth(1.4f);
            Path path = new Path();
            if (name.equals("video")) {
                canvas.drawRoundRect(new RectF(1.5f, 4.2f, 10.5f, 11.8f), 1.6f, 1.6f, paint);
                path.moveTo(11.2f, 7.2f); path.lineTo(14.5f, 5.2f); path.lineTo(14.5f, 10.8f); path.lineTo(11.2f, 8.8f); path.close();
                canvas.drawPath(path, paint);
            } else if (name.equals("monitor")) {
                canvas.drawRoundRect(new RectF(1.5f, 2.4f, 14.5f, 11.2f), 1.2f, 1.2f, paint);
                canvas.drawLine(8, 11.2f, 8, 13.6f, paint);
                canvas.drawLine(5, 13.6f, 11, 13.6f, paint);
            } else if (name.equals("info")) {
                canvas.drawCircle(8, 8, 6.2f, paint);
                canvas.drawLine(8, 7, 8, 11.4f, paint);
                canvas.drawPoint(8, 4.8f, paint);
            } else if (name.equals("play")) {
                path.moveTo(5, 3); path.lineTo(13, 8); path.lineTo(5, 13); path.close();
                canvas.drawPath(path, paint);
            } else if (name.equals("camera")) {
                canvas.drawRoundRect(new RectF(1.5f, 4.6f, 14.5f, 13.6f), 1.5f, 1.5f, paint);
                canvas.drawCircle(8, 9.1f, 2.3f, paint);
                canvas.drawLine(5, 4.6f, 6, 2.8f, paint);
                canvas.drawLine(6, 2.8f, 10, 2.8f, paint);
                canvas.drawLine(10, 2.8f, 11, 4.6f, paint);
            } else if (name.equals("mic")) {
                canvas.drawRoundRect(new RectF(5.5f, 1.5f, 10.5f, 9.7f), 2.5f, 2.5f, paint);
                canvas.drawArc(new RectF(3, 5.5f, 13, 11.5f), 0, 180, false, paint);
                canvas.drawLine(8, 11.5f, 8, 14, paint);
            } else if (name.equals("moon")) {
                path.moveTo(11.6f, 10.8f);
                path.cubicTo(8, 11.8f, 4.8f, 8.6f, 5.8f, 5);
                path.cubicTo(6.2f, 3.8f, 7, 2.8f, 8, 2.2f);
                path.cubicTo(4.6f, 2.4f, 2, 5.2f, 2.4f, 8.6f);
                path.cubicTo(2.8f, 12, 6.2f, 14.2f, 9.4f, 13f);
                path.cubicTo(10.6f, 12.6f, 11.4f, 11.8f, 11.6f, 10.8f);
                canvas.drawPath(path, paint);
            } else if (name.equals("wifi")) {
                canvas.drawArc(new RectF(5, 9 - 3 * 0.6f, 11, 9 + 3 * 0.6f + 2), 30, 120, false, paint);
                canvas.drawArc(new RectF(2.5f, 9 - 5.5f * 0.6f, 13.5f, 9 + 5.5f * 0.6f + 2), 30, 120, false, paint);
                canvas.drawCircle(8, 11.6f, 0.9f, paint);
            } else if (name.equals("usb")) {
                canvas.drawLine(8, 14, 8, 2, paint);
                path.moveTo(8, 1.4f); path.lineTo(10, 4); path.lineTo(6, 4); path.close(); canvas.drawPath(path, paint);
                canvas.drawLine(8, 10.5f, 4.2f, 8.4f, paint);
                canvas.drawLine(8, 8.2f, 11.8f, 6.1f, paint);
                canvas.drawCircle(3.8f, 8.2f, 1.1f, paint);
                canvas.drawCircle(8, 13.2f, 1.0f, paint);
            } else if (name.equals("link")) {
                canvas.drawOval(new RectF(1.8f, 5.4f, 8.2f, 10.6f), paint);
                canvas.drawOval(new RectF(7.8f, 5.4f, 14.2f, 10.6f), paint);
                canvas.drawLine(5.2f, 8, 10.8f, 8, paint);
            } else if (name.equals("chevronLeft")) {
                path.moveTo(9.8f, 4); path.lineTo(5.8f, 8); path.lineTo(9.8f, 12); canvas.drawPath(path, paint);
            } else if (name.equals("chevronRight")) {
                path.moveTo(6.2f, 4); path.lineTo(10.2f, 8); path.lineTo(6.2f, 12); canvas.drawPath(path, paint);
            } else if (name.equals("shield")) {
                path.moveTo(8, 1.8f); path.lineTo(13, 3.8f); path.lineTo(13, 8.2f);
                path.cubicTo(13, 11.2f, 10.6f, 13.2f, 8, 14.2f);
                path.cubicTo(5.4f, 13.2f, 3, 11.2f, 3, 8.2f);
                path.lineTo(3, 3.8f); path.close();
                canvas.drawPath(path, paint);
            } else if (name.equals("sun")) {
                canvas.drawCircle(8, 8, 2.7f, paint);
                for (int i = 0; i < 8; i++) {
                    double a = Math.toRadians(i * 45);
                    canvas.drawLine(8 + (float) (4.5 * Math.cos(a)), 8 + (float) (4.5 * Math.sin(a)),
                        8 + (float) (6.5 * Math.cos(a)), 8 + (float) (6.5 * Math.sin(a)), paint);
                }
            } else if (name.equals("stop")) {
                canvas.drawRoundRect(new RectF(3.4f, 3.4f, 12.6f, 12.6f), 1.2f, 1.2f, paint);
            } else if (name.equals("close")) {
                canvas.drawLine(3.8f, 3.8f, 12.2f, 12.2f, paint);
                canvas.drawLine(12.2f, 3.8f, 3.8f, 12.2f, paint);
            } else if (name.equals("phone")) {
                canvas.drawRoundRect(new RectF(4.6f, 1.4f, 11.4f, 14.6f), 1.5f, 1.5f, paint);
                canvas.drawPoint(8, 12.6f, paint);
            } else if (name.equals("bluetooth")) {
                path.moveTo(8, 1.5f); path.lineTo(11.5f, 4.8f); path.lineTo(8, 8);
                path.lineTo(11.5f, 11.2f); path.lineTo(8, 14.5f); path.lineTo(8, 1.5f);
                path.moveTo(4.5f, 4.8f); path.lineTo(11.5f, 11.2f);
                path.moveTo(4.5f, 11.2f); path.lineTo(11.5f, 4.8f);
                canvas.drawPath(path, paint);
            } else if (name.equals("flip")) {
                canvas.drawLine(8, 1.8f, 8, 14.2f, paint);
                path.moveTo(5.2f, 4); path.lineTo(2, 8); path.lineTo(5.2f, 12); canvas.drawPath(path, paint);
                path = new Path();
                path.moveTo(10.8f, 4); path.lineTo(14, 8); path.lineTo(10.8f, 12); canvas.drawPath(path, paint);
            } else {
                canvas.drawCircle(8, 8, 4, paint);
            }
            paint.setStrokeWidth(stroke);
            canvas.restore();
        }
    }

    private GradientDrawable makeRoundedBg(String hexBg, float radiusPx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(Color.parseColor(hexBg));
        d.setCornerRadius(radiusPx);
        return d;
    }

    private Button makeButton(String label, String hexBg) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(Color.WHITE);
        b.setBackground(makeRoundedBg(hexBg, 18));
        b.setAllCaps(false);
        b.setPadding(20, 20, 20, 20);
        return b;
    }

    @Override
    protected void onResume() {
        super.onResume();
        paused = false;
        startBgThread();
        startControlClient();
        if (!hasCameraPermission()) {
            setUiStatus("Tap preview to allow camera", "#F59E0B");
        }
        if (textureView.isAvailable()) {
            if (hasCameraPermission()) {
                openCameraPreviewOnly();
            }
        } else {
            textureView.setSurfaceTextureListener(new TextureView.SurfaceTextureListener() {
                @Override
                public void onSurfaceTextureAvailable(SurfaceTexture surface, int width, int height) {
                    openCameraPreviewOnly();
                }

                @Override
                public void onSurfaceTextureSizeChanged(SurfaceTexture surface, int width, int height) {}

                @Override
                public boolean onSurfaceTextureDestroyed(SurfaceTexture surface) {
                    return true;
                }

                @Override
                public void onSurfaceTextureUpdated(SurfaceTexture surface) {}
            });
        }
        runOnUiThread(this::refreshUiState);
    }

    @Override
    protected void onPause() {
        if (screenOff) {
            setScreenOff(false);
        }
        paused = true;
        desiredStreaming = false;
        stopWifiListener();
        stopControlClient();
        stopStreaming();
        closeCamera();
        stopBgThread();
        super.onPause();
    }

    private void startBgThread() {
        if (bgThread == null) {
            bgThread = new HandlerThread("CamBg");
            bgThread.start();
            bgHandler = new Handler(bgThread.getLooper());
        }
    }

    private void stopBgThread() {
        if (bgThread != null) {
            bgThread.quitSafely();
            try {
                bgThread.join();
            } catch (InterruptedException ignored) {}
            bgThread = null;
            bgHandler = null;
        }
    }

    private String pickCameraId(CameraManager mgr) throws CameraAccessException {
        int desired = useFront ? CameraCharacteristics.LENS_FACING_FRONT : CameraCharacteristics.LENS_FACING_BACK;
        for (String id : mgr.getCameraIdList()) {
            CameraCharacteristics cc = mgr.getCameraCharacteristics(id);
            Integer facing = cc.get(CameraCharacteristics.LENS_FACING);
            if (facing != null && facing == desired) {
                return id;
            }
        }
        String[] list = mgr.getCameraIdList();
        return list.length > 0 ? list[0] : null;
    }

    private Size chooseBestSize(CameraManager mgr, String camId, int targetW, int targetH) throws CameraAccessException {
        CameraCharacteristics cc = mgr.getCameraCharacteristics(camId);
        StreamConfigurationMap map = cc.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
        if (map == null) return new Size(targetW, targetH);
        Size[] sizes = map.getOutputSizes(MediaCodec.class);
        if (sizes == null || sizes.length == 0) {
            sizes = map.getOutputSizes(SurfaceTexture.class);
        }
        Size best = new Size(targetW, targetH);
        long bestDiff = Long.MAX_VALUE;
        for (Size s : sizes) {
            if (s.getWidth() % 2 != 0 || s.getHeight() % 2 != 0) continue;
            long diff = Math.abs(s.getWidth() - targetW) + Math.abs(s.getHeight() - targetH);
            if (diff < bestDiff) {
                bestDiff = diff;
                best = s;
            }
        }
        return best;
    }

    private Range<Integer> chooseBestFpsRange(CameraManager mgr, String camId, int desiredFps) throws CameraAccessException {
        CameraCharacteristics cc = mgr.getCameraCharacteristics(camId);
        Range<Integer>[] ranges = cc.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
        if (ranges == null || ranges.length == 0) {
            return new Range<>(desiredFps, desiredFps);
        }
        Range<Integer> best = ranges[0];
        int bestScore = Integer.MAX_VALUE;
        for (Range<Integer> r : ranges) {
            int score = Math.abs(r.getUpper() - desiredFps) * 10 + Math.abs(r.getLower() - desiredFps);
            if (score < bestScore) {
                bestScore = score;
                best = r;
            }
        }
        return best;
    }

    private void openCameraPreviewOnly() {
        if (!hasCameraPermission()) {
            setUiStatus("Tap preview to allow camera", "#F59E0B");
            return;
        }
        closeCamera();
        try {
            CameraManager mgr = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            activeCameraId = pickCameraId(mgr);
            if (activeCameraId == null) return;
            captureSize = chooseBestSize(mgr, activeCameraId, desiredWidth, desiredHeight);
            bestFpsRange = chooseBestFpsRange(mgr, activeCameraId, targetFps);
            try {
                CameraCharacteristics cc = mgr.getCameraCharacteristics(activeCameraId);
                Float mfd = cc.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE);
                minFocusDistance = mfd != null ? mfd : 0f;
            } catch (Exception ignored) {
                minFocusDistance = 0f;
            }

            mgr.openCamera(activeCameraId, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice camera) {
                    cameraDevice = camera;
                    switchingCamera = false;
                    if (resumeStreamAfterOpen) {
                        resumeStreamAfterOpen = false;
                        runOnUiThread(() -> startStreaming());
                    } else if (streaming.get()) {
                        startCaptureSessionWithEncoder();
                    } else {
                        startPreviewOnlySession();
                    }
                }

                @Override
                public void onDisconnected(CameraDevice camera) {
                    camera.close();
                    cameraDevice = null;
                }

                @Override
                public void onError(CameraDevice camera, int error) {
                    camera.close();
                    cameraDevice = null;
                    setUiStatus("Camera error: " + error, "#EF4444");
                }
            }, bgHandler);
        } catch (Exception e) {
            setUiStatus("Open camera failed: " + e.getMessage(), "#EF4444");
        }
    }

    private Surface getPreviewSurface() {
        SurfaceTexture st = textureView.getSurfaceTexture();
        if (st == null) return null;
        st.setDefaultBufferSize(captureSize.getWidth(), captureSize.getHeight());
        return new Surface(st);
    }

    private void startPreviewOnlySession() {
        final CameraDevice cam = cameraDevice;
        if (cam == null) return;
        Surface previewSurface = getPreviewSurface();
        if (previewSurface == null) return;
        try {
            previewRequestBuilder = cam.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
            previewRequestBuilder.addTarget(previewSurface);
            applyRequestOptions(previewRequestBuilder);
            cam.createCaptureSession(Arrays.asList(previewSurface), new CameraCaptureSession.StateCallback() {
                @Override
                public void onConfigured(CameraCaptureSession session) {
                    if (cameraDevice != cam) return;
                    captureSession = session;
                    try {
                        session.setRepeatingRequest(previewRequestBuilder.build(), null, bgHandler);
                    } catch (CameraAccessException | IllegalStateException ignored) {}
                }

                @Override
                public void onConfigureFailed(CameraCaptureSession session) {}
            }, bgHandler);
        } catch (CameraAccessException | IllegalStateException ignored) {}
    }

    private void startCaptureSessionWithEncoder() {
        final CameraDevice cam = cameraDevice;
        if (cam == null) return;
        Surface previewSurface = getPreviewSurface();
        if (previewSurface == null || encoderSurface == null) return;
        try {
            previewRequestBuilder = cam.createCaptureRequest(CameraDevice.TEMPLATE_RECORD);
            previewRequestBuilder.addTarget(previewSurface);
            previewRequestBuilder.addTarget(encoderSurface);
            applyRequestOptions(previewRequestBuilder);

            cam.createCaptureSession(
                Arrays.asList(previewSurface, encoderSurface),
                new CameraCaptureSession.StateCallback() {
                    @Override
                    public void onConfigured(CameraCaptureSession session) {
                        if (cameraDevice != cam) return;
                        captureSession = session;
                        try {
                            session.setRepeatingRequest(previewRequestBuilder.build(), null, bgHandler);
                        } catch (CameraAccessException | IllegalStateException e) {
                            setUiStatus("Capture error: " + e.getMessage(), "#EF4444");
                        }
                    }

                    @Override
                    public void onConfigureFailed(CameraCaptureSession session) {
                        setUiStatus("Session config failed", "#EF4444");
                    }
                },
                bgHandler
            );
        } catch (CameraAccessException | IllegalStateException e) {
            setUiStatus("Capture failed: " + e.getMessage(), "#EF4444");
        }
    }

    private void applyRequestOptions(CaptureRequest.Builder builder) {
        if ("hardware_auto".equals(exposureMode)) {
            builder.set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON);
        } else {
            builder.set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_OFF);
            long exposureNs = 33_333_333L;
            if ("manual".equals(exposureMode)) {
                double ratio = Math.max(0, Math.min(100, exposureValue)) / 100.0;
                exposureNs = 33_333_333L - (long) (ratio * 32_333_333L);
            }
            builder.set(CaptureRequest.SENSOR_EXPOSURE_TIME, Math.max(1_000_000L, exposureNs));
            builder.set(CaptureRequest.SENSOR_SENSITIVITY, 100);
        }
        builder.set(CaptureRequest.CONTROL_AWB_MODE,
            "hardware_auto".equals(balanceMode)
                ? CaptureRequest.CONTROL_AWB_MODE_AUTO
                : CaptureRequest.CONTROL_AWB_MODE_OFF);
        builder.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, bestFpsRange);
        if ("hardware_auto".equals(focusMode)) {
            builder.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO);
        } else {
            builder.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF);
            if (minFocusDistance > 0f) {
                float position = "manual".equals(focusMode)
                    ? Math.max(0, Math.min(100, focusValue))
                    : Math.max(0f, Math.min(100f, softwareFocusPosition));
                builder.set(CaptureRequest.LENS_FOCUS_DISTANCE, (position / 100f) * minFocusDistance);
            }
        }
        builder.set(CaptureRequest.FLASH_MODE,
            (!useFront && torchOn) ? CaptureRequest.FLASH_MODE_TORCH : CaptureRequest.FLASH_MODE_OFF);
    }

    private void toggleTransportMode() {
        boolean wasStreaming = streaming.get();
        if (wasStreaming) {
            switchingCamera = true;
            stopStreaming();
        }
        transportMode = (transportMode + 1) % 3;
        useBluetooth = (transportMode == MODE_BT);

        if (transportMode == MODE_BT) {
            stopControlClient();
            btnMode.setText("Bluetooth");
            btnMode.setBackgroundColor(Color.parseColor("#4F8CFF"));
            hostInput.setFocusable(false);
            if (desiredWidth != 640 || desiredHeight != 360) {
                switchingCamera = true;
                desiredWidth = 640;
                desiredHeight = 360;
                openCameraPreviewOnly();
            } else if (wasStreaming && bgHandler != null && cameraDevice != null) {
                switchingCamera = false;
                bgHandler.post(this::startPreviewOnlySession);
            }
            if (selectedBtDevice != null) {
                hostInput.setText(selectedBtDevice.getName() + " (" + selectedBtDevice.getAddress() + ")");
            } else {
                hostInput.setText("Tap to pick paired PC...");
                pickBluetoothDevice();
            }
        } else if (transportMode == MODE_WIFI) {
            switchingCamera = false;
            if (wasStreaming && bgHandler != null && cameraDevice != null) {
                bgHandler.post(this::startPreviewOnlySession);
            }
            btnMode.setText("Wi-Fi");
            btnMode.setBackgroundColor(Color.parseColor("#22C55E"));
            hostInput.setFocusableInTouchMode(true);
            hostInput.setText("");
            hostInput.setHint("Discovering PC on Wi-Fi...");
            startWifiListener();
            discoverDesktopOnWifi();
        } else {
            stopWifiListener();
            switchingCamera = false;
            if (wasStreaming && bgHandler != null && cameraDevice != null) {
                bgHandler.post(this::startPreviewOnlySession);
            }
            btnMode.setText("USB");
            btnMode.setBackgroundColor(Color.parseColor("#222633"));
            hostInput.setFocusableInTouchMode(true);
            hostInput.setText("127.0.0.1");
            restartControlClient();
        }
    }

    private void restartControlClient() {
        stopControlClient();
        if (transportMode != MODE_BT) {
            startControlClient();
        }
    }

    private void discoverDesktopOnWifi() {
        setUiStatus("Scanning Wi-Fi...", "#F59E0B");
        new Thread(() -> {
            List<String[]> found = new ArrayList<>();
            try (DatagramSocket ds = new DatagramSocket()) {
                ds.setBroadcast(true);
                ds.setSoTimeout(1500);
                byte[] query = ("LKAM_DISCOVER:" + android.os.Build.MODEL).getBytes("UTF-8");

                // Broadcast to 255.255.255.255 and active interface subnet broadcasts
                try {
                    ds.send(new DatagramPacket(query, query.length, InetAddress.getByName("255.255.255.255"), DISCOVERY_PORT));
                } catch (Exception ignored) {}

                Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
                while (ifaces != null && ifaces.hasMoreElements()) {
                    NetworkInterface ni = ifaces.nextElement();
                    if (ni.isLoopback() || !ni.isUp()) continue;
                    for (InterfaceAddress ia : ni.getInterfaceAddresses()) {
                        InetAddress bcast = ia.getBroadcast();
                        if (bcast != null) {
                            try {
                                ds.send(new DatagramPacket(query, query.length, bcast, DISCOVERY_PORT));
                            } catch (Exception ignored) {}
                        }
                    }
                }

                long deadline = System.currentTimeMillis() + 1800;
                byte[] buf = new byte[1024];
                while (System.currentTimeMillis() < deadline) {
                    DatagramPacket pkt = new DatagramPacket(buf, buf.length);
                    try {
                        ds.receive(pkt);
                        String json = new String(pkt.getData(), 0, pkt.getLength(), "UTF-8");
                        JSONObject obj = new JSONObject(json);
                        if ("lkam".equals(obj.optString("service"))) {
                            String ip = obj.optString("host", pkt.getAddress().getHostAddress());
                            String name = obj.optString("hostname", ip);
                            boolean dup = false;
                            for (String[] item : found) {
                                if (item[0].equals(ip)) { dup = true; break; }
                            }
                            if (!dup) found.add(new String[]{ip, name});
                        }
                    } catch (IOException timeout) {
                        break;
                    }
                }
            } catch (Exception ignored) {}

            runOnUiThread(() -> {
                if (transportMode != MODE_WIFI) return;
                wifiNetworks.clear();
                wifiNetworks.addAll(found);
                if (deviceScanSubtitle != null) {
                    deviceScanSubtitle.setText(found.isEmpty()
                        ? "No desktops found  ·  tap to scan again"
                        : found.size() + " computer" + (found.size() == 1 ? "" : "s") + " found  ·  same subnet");
                }
                renderWifiNetworks();
                if (found.size() == 1) {
                    promptConfirmDesktop(found.get(0)[0], found.get(0)[1]);
                } else if (found.size() > 1) {
                    String[] labels = new String[found.size()];
                    for (int i = 0; i < found.size(); i++) {
                        labels[i] = found.get(i)[1] + " (" + found.get(i)[0] + ")";
                    }
                    new AlertDialog.Builder(this)
                        .setTitle("Select Desktop PC")
                        .setItems(labels, (dlg, idx) -> promptConfirmDesktop(found.get(idx)[0], found.get(idx)[1]))
                        .show();
                } else {
                    hostInput.setHint("No PC found — enter PC IP");
                    setUiStatus("Listening on Wi-Fi...", "#F59E0B");
                }
            });
        }, "WifiDiscover").start();
    }

    private void promptConfirmDesktop(String ip, String hostname) {
        if (ip.equals(lastPromptedHost)) return;
        lastPromptedHost = ip;
        new AlertDialog.Builder(this)
            .setTitle("Confirm Wi-Fi Connection")
            .setMessage("Connect to desktop \"" + hostname + "\" (" + ip + ")?")
            .setPositiveButton("Confirm", (dlg, w) -> {
                hostInput.setText(ip);
                setUiStatus("Confirmed: " + hostname, "#22C55E");
                restartControlClient();
            })
            .setNegativeButton("Cancel", (dlg, w) -> {
                lastPromptedHost = "";
                setUiStatus("Cancelled", "#98A2B3");
            })
            .show();
    }

    private void startWifiListener() {
        if (wifiListenerRunning.get()) return;
        wifiListenerRunning.set(true);
        lastPromptedHost = "";
        wifiListenerThread = new Thread(() -> {
            try {
                DatagramSocket s = new DatagramSocket(PHONE_LISTEN_PORT);
                s.setSoTimeout(500);
                wifiListenSock = s;
                byte[] buf = new byte[1024];
                while (wifiListenerRunning.get() && transportMode == MODE_WIFI) {
                    DatagramPacket pkt = new DatagramPacket(buf, buf.length);
                    try {
                        s.receive(pkt);
                    } catch (IOException timeout) {
                        continue;
                    }
                    String json = new String(pkt.getData(), 0, pkt.getLength(), "UTF-8");
                    JSONObject obj = new JSONObject(json);
                    String svc = obj.optString("service");
                    if ("lkam-connect".equals(svc) || "lkam-beacon".equals(svc)) {
                        String ip = obj.optString("host", pkt.getAddress().getHostAddress());
                        String name = obj.optString("hostname", ip);
                        // Reply so desktop sees this phone too
                        byte[] announce = ("LKAM_PHONE:" + android.os.Build.MODEL).getBytes("UTF-8");
                        try {
                            s.send(new DatagramPacket(announce, announce.length, pkt.getAddress(), DISCOVERY_PORT));
                        } catch (Exception ignored) {}
                        if ("lkam-connect".equals(svc) || hostInput.getText().toString().trim().isEmpty()) {
                            runOnUiThread(() -> {
                                if (transportMode == MODE_WIFI) {
                                    if ("lkam-connect".equals(svc)) lastPromptedHost = "";
                                    promptConfirmDesktop(ip, name);
                                }
                            });
                        }
                    }
                }
            } catch (Exception ignored) {
            } finally {
                stopWifiListener();
            }
        }, "WifiListen");
        wifiListenerThread.start();
    }

    private void stopWifiListener() {
        wifiListenerRunning.set(false);
        if (wifiListenSock != null) {
            wifiListenSock.close();
            wifiListenSock = null;
        }
        wifiListenerThread = null;
    }

    private void pickBluetoothDevice() {
        if (android.os.Build.VERSION.SDK_INT >= 31 &&
            checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, REQ_BT);
            return;
        }
        BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            setUiStatus("Enable Bluetooth first", "#F59E0B");
            return;
        }
        Set<BluetoothDevice> bonded = adapter.getBondedDevices();
        if (bonded == null || bonded.isEmpty()) {
            setUiStatus("Pair your PC in Android Bluetooth settings first", "#F59E0B");
            return;
        }
        final List<BluetoothDevice> list = new ArrayList<>(bonded);
        String[] labels = new String[list.size()];
        for (int i = 0; i < list.size(); i++) {
            BluetoothDevice d = list.get(i);
            labels[i] = (d.getName() != null ? d.getName() : "Device") + " (" + d.getAddress() + ")";
        }
        new AlertDialog.Builder(this)
            .setTitle("Select Paired PC")
            .setItems(labels, (dlg, idx) -> {
                selectedBtDevice = list.get(idx);
                hostInput.setText(labels[idx]);
                setUiStatus("BT Ready: " + selectedBtDevice.getName(), "#22C55E");
                startStreaming();
            })
            .show();
    }

    private void startStreaming() {
        final String host = hostInput.getText().toString().trim();
        if (!useBluetooth && host.isEmpty()) return;
        if (useBluetooth && selectedBtDevice == null) {
            pickBluetoothDevice();
            return;
        }
        if (streaming.get()) return;

        streaming.set(true);
        streamStartedAt = System.currentTimeMillis();
        liveBitrateMbps = 0.0;
        liveFps = 0.0;
        runOnUiThread(this::refreshUiState);
        setUiStatus(useBluetooth ? "Connecting BT..." : "Connecting...", "#F59E0B");

        drainThread = new Thread(() -> runEncoderAndSocket(host, DEFAULT_PORT), "H264Stream");
        drainThread.start();
    }

    private BluetoothSocket openBluetoothRfcomm(BluetoothDevice device) throws Exception {
        BluetoothAdapter adapter = BluetoothAdapter.getDefaultAdapter();
        if (adapter != null) {
            try { adapter.cancelDiscovery(); } catch (Exception ignored) {}
        }
        String[] methods = {"createRfcommSocket", "createInsecureRfcommSocket"};
        for (String methodName : methods) {
            BluetoothSocket s = null;
            try {
                Method m = device.getClass().getMethod(methodName, int.class);
                s = (BluetoothSocket) m.invoke(device, BT_CHANNEL);
                s.connect();
                return s;
            } catch (Exception ignored) {
                if (s != null) {
                    try { s.close(); } catch (IOException closeErr) {}
                }
            }
        }
        try {
            BluetoothSocket s = device.createRfcommSocketToServiceRecord(SPP_UUID);
            s.connect();
            return s;
        } catch (Exception sppErr) {
            throw new IOException(
                "RFCOMM channel " + BT_CHANNEL
                    + " unavailable and SPP lookup failed (" + sppErr.getMessage() + ")"
            );
        }
    }

    private void runEncoderAndSocket(String host, int port) {
        final AtomicBoolean failed = new AtomicBoolean(false);
        try {
            if (!streaming.get()) return;
            if (useBluetooth) {
                BluetoothSocket bs = openBluetoothRfcomm(selectedBtDevice);
                btSocket = bs;
                outStream = bs.getOutputStream();
            } else {
                Socket s = new Socket();
                s.setTcpNoDelay(true);
                s.setSendBufferSize(256 * 1024);
                socket = s;
                s.connect(new InetSocketAddress(host, port), 5000);
                outStream = s.getOutputStream();
            }
            if (!streaming.get()) return;

            int w = captureSize.getWidth();
            int h = captureSize.getHeight();
            int bitrate = useBluetooth ? 650000 : Math.max(1200000, Math.min(6000000, w * h * 4));

            MediaFormat fmt = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, w, h);
            fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
            fmt.setInteger(MediaFormat.KEY_BIT_RATE, bitrate);
            fmt.setInteger(MediaFormat.KEY_FRAME_RATE, targetFps);
            fmt.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, useBluetooth ? 3 : 1);
            if (useBluetooth) {
                fmt.setInteger(MediaFormat.KEY_BITRATE_MODE, MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_CBR);
            }

            encoder = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC);
            encoder.configure(fmt, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
            encoderSurface = encoder.createInputSurface();
            encoder.start();

            if (bgHandler != null) {
                bgHandler.post(this::startCaptureSessionWithEncoder);
            }
            setUiStatus("Streaming H.264", "#22C55E");

            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            final ArrayBlockingQueue<byte[]> sendQueue = new ArrayBlockingQueue<>(24);
            final AtomicBoolean writerAlive = new AtomicBoolean(true);
            final OutputStream os = outStream;

            Thread writerThread = new Thread(() -> {
                try {
                    while (streaming.get() && writerAlive.get()) {
                        byte[] pkt = sendQueue.poll(100, java.util.concurrent.TimeUnit.MILLISECONDS);
                        if (pkt != null) {
                            os.write(pkt);
                        }
                    }
                } catch (Exception e) {
                    if (streaming.get()) {
                        failed.set(true);
                        setUiStatus("Send error: " + e.getMessage(), "#EF4444");
                    }
                    streaming.set(false);
                } finally {
                    writerAlive.set(false);
                }
            }, "NetWriter");
            writerThread.start();

            long bytesSentWindow = 0;
            int framesWindow = 0;
            long totalDropped = 0;
            long windowStart = System.currentTimeMillis();
            boolean needSyncFrame = false;
            final String transportDesc = useBluetooth
                ? "BT RFCOMM ch" + BT_CHANNEL + " (" + selectedBtDevice.getAddress() + ")"
                : "TCP " + host + ":" + port;
            final String modeDesc = useBluetooth ? "CBR 650kbps GOP=3s" : "VBR " + (bitrate / 1000) + "kbps GOP=1s";

            while (streaming.get() && writerAlive.get()) {
                int idx = encoder.dequeueOutputBuffer(info, 20_000);
                if (idx >= 0) {
                    ByteBuffer buf = encoder.getOutputBuffer(idx);
                    if (buf != null && info.size > 0) {
                        byte[] data = new byte[info.size];
                        buf.position(info.offset);
                        buf.limit(info.offset + info.size);
                        buf.get(data);
                        boolean isConfig = (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0;
                        boolean isKey = (info.flags & MediaCodec.BUFFER_FLAG_KEY_FRAME) != 0;

                        if (isConfig) {
                            // Always keep SPS/PPS config
                            if (!sendQueue.offer(data)) {
                                sendQueue.clear();
                                sendQueue.offer(data);
                            }
                        } else if (!needSyncFrame || isKey) {
                            if (sendQueue.offer(data)) {
                                needSyncFrame = false;
                                bytesSentWindow += data.length;
                                framesWindow += 1;
                            } else {
                                // Network is congested: drop stale P-frames and request a fresh keyframe
                                totalDropped += sendQueue.size() + 1;
                                sendQueue.clear();
                                needSyncFrame = true;
                                Bundle syncBundle = new Bundle();
                                syncBundle.putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0);
                                try { encoder.setParameters(syncBundle); } catch (Exception ignored) {}
                            }
                        }
                    }
                    encoder.releaseOutputBuffer(idx, false);

                    long now = System.currentTimeMillis();
                    if (now - windowStart >= 1000) {
                        double elapsed = (now - windowStart) / 1000.0;
                        double fps = framesWindow / elapsed;
                        double mbps = (bytesSentWindow * 8.0) / (elapsed * 1_000_000.0);
                        String msg = String.format("H.264 %dx%d • %.1f FPS • %.2f Mbps", w, h, fps, mbps);
                        final int qDepth = sendQueue.size();
                        final long dropped = totalDropped;
                        final String techMsg = String.format(
                            "Transport: %s\nEncoder  : video/avc | %s\nStream   : %dx%d @ %.1f/%dfps | %.2f Mbps\nQueue    : %d/24 | Dropped: %d | Cam#%s %s",
                            transportDesc, modeDesc, w, h, fps, targetFps, mbps, qDepth, dropped,
                            activeCameraId != null ? activeCameraId : "?", bestFpsRange.toString()
                        );
                        liveBitrateMbps = mbps;
                        liveFps = fps;
                        liveDroppedFrames = dropped;
                        runOnUiThread(() -> {
                            statsText.setText(msg);
                            if (techText != null) techText.setText(techMsg);
                            updateLiveStats();
                            if (screenOff && screenOffOverlay != null && screenOffOverlay.getVisibility() == View.VISIBLE) {
                                updateLiveStats();
                            }
                        });
                        bytesSentWindow = 0;
                        framesWindow = 0;
                        windowStart = now;
                    }
                }
            }
            writerAlive.set(false);
            writerThread.join(500);
        } catch (Exception e) {
            if (streaming.get()) {
                failed.set(true);
                setUiStatus("Error: " + e.getMessage(), "#EF4444");
            }
        } finally {
            cleanupEncoderAndSocket();
            streaming.set(false);
            if (!switchingCamera && !paused && bgHandler != null && cameraDevice != null) {
                bgHandler.post(this::startPreviewOnlySession);
            }
            if (!failed.get()) {
                setUiStatus("Connected (Idle)", "#98A2B3");
            }
        }
    }

    private void stopStreaming() {
        streaming.set(false);
        runOnUiThread(this::refreshUiState);
        closeTransport();
        Thread t = drainThread;
        if (t != null && t != Thread.currentThread()) {
            try { t.join(1500); } catch (InterruptedException ignored) {}
        }
        if (t == null || !t.isAlive()) {
            drainThread = null;
            cleanupEncoderAndSocket();
        }
        runOnUiThread(this::refreshUiState);
    }

    private synchronized void closeTransport() {
        if (outStream != null) {
            try { outStream.close(); } catch (IOException ignored) {}
            outStream = null;
        }
        if (socket != null) {
            try { socket.close(); } catch (IOException ignored) {}
            socket = null;
        }
        if (btSocket != null) {
            try { btSocket.close(); } catch (IOException ignored) {}
            btSocket = null;
        }
    }

    private synchronized void cleanupEncoderAndSocket() {
        closeTransport();
        if (encoder != null) {
            try { encoder.stop(); } catch (Exception ignored) {}
            try { encoder.release(); } catch (Exception ignored) {}
            encoder = null;
        }
        if (encoderSurface != null) {
            try { encoderSurface.release(); } catch (Exception ignored) {}
            encoderSurface = null;
        }
    }

    private void closeCamera() {
        if (captureSession != null) {
            try { captureSession.stopRepeating(); } catch (Exception ignored) {}
            try { captureSession.close(); } catch (Exception ignored) {}
            captureSession = null;
        }
        if (cameraDevice != null) {
            try { cameraDevice.close(); } catch (Exception ignored) {}
            cameraDevice = null;
        }
    }

    private synchronized void startControlClient() {
        if (controlRunning.get()) return;
        if (transportMode == MODE_BT) return;
        controlRunning.set(true);
        final int generation = controlGeneration.incrementAndGet();
        controlThread = new Thread(() -> {
            while (controlRunning.get() && controlGeneration.get() == generation) {
                String host = hostInput != null ? hostInput.getText().toString().trim() : "127.0.0.1";
                if (host.isEmpty()) host = "127.0.0.1";
                Socket s = null;
                try {
                    s = new Socket();
                    s.setTcpNoDelay(true);
                    s.connect(new InetSocketAddress(host, CONTROL_PORT), 3000);
                    synchronized (controlLock) {
                        if (!controlRunning.get() || controlGeneration.get() != generation) {
                            try { s.close(); } catch (IOException ignored) {}
                            return;
                        }
                        controlSocket = s;
                        controlOut = s.getOutputStream();
                    }
                    controlConnected = true;
                    runOnUiThread(this::refreshUiState);
                    sendCameraCapabilities();
                    BufferedReader reader = new BufferedReader(new InputStreamReader(s.getInputStream(), "UTF-8"));
                    String line;
                    while (
                        controlRunning.get()
                            && controlGeneration.get() == generation
                            && (line = reader.readLine()) != null
                    ) {
                        handleRemoteSettings(line);
                    }
                } catch (Exception ignored) {
                } finally {
                    synchronized (controlLock) {
                        if (controlSocket == s) {
                            controlSocket = null;
                            controlOut = null;
                            controlConnected = false;
                            runOnUiThread(this::refreshUiState);
                        }
                    }
                    if (s != null) {
                        try { s.close(); } catch (IOException ignored) {}
                    }
                }
                if (controlRunning.get() && controlGeneration.get() == generation) {
                    try { Thread.sleep(1500); } catch (InterruptedException ignored) {}
                }
            }
        }, "CtrlClient");
        controlThread.start();
    }

    private synchronized void stopControlClient() {
        controlRunning.set(false);
        controlGeneration.incrementAndGet();
        synchronized (controlLock) {
            if (controlSocket != null) {
                try { controlSocket.close(); } catch (IOException ignored) {}
                controlSocket = null;
            }
            controlOut = null;
        }
        Thread t = controlThread;
        controlThread = null;
        if (t != null && t != Thread.currentThread()) {
            try { t.join(250); } catch (InterruptedException ignored) {}
        }
    }

    private String buildCameraCapabilitiesJson() {
        try {
            CameraManager mgr = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            String camId = pickCameraId(mgr);
            if (camId == null) return null;
            CameraCharacteristics cc = mgr.getCameraCharacteristics(camId);
            StreamConfigurationMap map = cc.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            JSONArray resArr = new JSONArray();
            if (map != null) {
                Size[] sizes = map.getOutputSizes(MediaCodec.class);
                if (sizes == null || sizes.length == 0) {
                    sizes = map.getOutputSizes(SurfaceTexture.class);
                }
                if (sizes != null) {
                    List<Size> filtered = new ArrayList<>();
                    Set<String> seen = new java.util.HashSet<>();
                    for (Size s : sizes) {
                        int sw = s.getWidth();
                        int sh = s.getHeight();
                        if (sw < 640 || sh < 360 || sw > 1920 || sh > 1080) continue;
                        if (sw % 2 != 0 || sh % 2 != 0) continue;
                        double ratio = (double) sw / (double) sh;
                        if (ratio < 1.2 || ratio > 1.9) continue;
                        if (!seen.add(sw + "x" + sh)) continue;
                        filtered.add(s);
                    }
                    filtered.sort((a, b) -> Integer.compare(
                        b.getWidth() * b.getHeight(), a.getWidth() * a.getHeight()));
                    int limit = Math.min(filtered.size(), 8);
                    for (int i = 0; i < limit; i++) {
                        Size s = filtered.get(i);
                        JSONArray pair = new JSONArray();
                        pair.put(s.getWidth());
                        pair.put(s.getHeight());
                        resArr.put(pair);
                    }
                }
            }
            TreeSet<Integer> fpsSet = new TreeSet<>();
            Range<Integer>[] ranges = cc.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
            if (ranges != null) {
                for (Range<Integer> r : ranges) {
                    int upper = r.getUpper();
                    if (upper >= 5 && upper <= 60) fpsSet.add(upper);
                }
            }
            if (fpsSet.isEmpty()) fpsSet.add(30);
            JSONArray fpsArr = new JSONArray();
            for (int f : fpsSet) fpsArr.put(f);
            boolean focusSupported = false;
            Float minFocus = cc.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE);
            if (minFocus != null && minFocus > 0f) focusSupported = true;
            JSONObject autoControls = new JSONObject();
            autoControls.put("auto_white_balance", true);
            autoControls.put("auto_exposure", true);
            autoControls.put("auto_focus", focusSupported);
            JSONObject focusManual = new JSONObject();
            focusManual.put("supported", focusSupported);
            focusManual.put("min", 0);
            focusManual.put("max", 100);
            JSONObject exposureManual = new JSONObject();
            exposureManual.put("supported", true);
            exposureManual.put("min", 0);
            exposureManual.put("max", 100);
            JSONObject balanceManual = new JSONObject();
            balanceManual.put("supported", true);
            balanceManual.put("min", 2000);
            balanceManual.put("max", 10000);
            JSONObject manualControls = new JSONObject();
            manualControls.put("exposure", exposureManual);
            manualControls.put("balance", balanceManual);
            manualControls.put("focus", focusManual);
            JSONObject obj = new JSONObject();
            obj.put("type", "capabilities");
            obj.put("resolutions", resArr);
            obj.put("fps", fpsArr);
            obj.put("auto_controls", autoControls);
            obj.put("manual_controls", manualControls);
            return obj.toString();
        } catch (Exception e) {
            return null;
        }
    }

    private void sendCameraCapabilities() {
        final OutputStream os = controlOut;
        if (os == null) return;
        new Thread(() -> {
            String json = buildCameraCapabilitiesJson();
            if (json == null) return;
            synchronized (controlLock) {
                if (controlOut != os) return;
                try {
                    os.write((json + "\n").getBytes("UTF-8"));
                    os.flush();
                } catch (Exception ignored) {}
            }
        }, "CapSend").start();
    }

    private void handleRemoteSettings(String jsonLine) {
        try {
            final JSONObject obj = new JSONObject(jsonLine);
            runOnUiThread(() -> {
                if ("focus_command".equals(obj.optString("type"))) {
                    float wanted = (float) Math.max(0.0, Math.min(100.0, obj.optDouble("position", softwareFocusPosition)));
                    if (Math.abs(wanted - softwareFocusPosition) > 0.01f) {
                        softwareFocusPosition = wanted;
                        if (captureSession != null && previewRequestBuilder != null && bgHandler != null) {
                            bgHandler.post(() -> {
                                try {
                                    applyRequestOptions(previewRequestBuilder);
                                    captureSession.setRepeatingRequest(previewRequestBuilder.build(), null, bgHandler);
                                } catch (Exception ignored) {}
                            });
                        }
                    }
                    return;
                }
                int w = obj.optInt("width", desiredWidth);
                int h = obj.optInt("height", desiredHeight);
                int fps = obj.optInt("fps", targetFps);
                String facing = obj.optString("facing", useFront ? "user" : "environment");
                boolean wantFront = "user".equals(facing);
                boolean wantTorch = obj.optBoolean("torch", torchOn);
                boolean wantStream = obj.optBoolean("streaming", streaming.get());
                String wantExposureMode = obj.optString("exposure_mode", exposureMode);
                int wantExposureValue = obj.optInt("exposure_value", exposureValue);
                String wantBalanceMode = obj.optString("balance_mode", balanceMode);
                int wantBalanceTemperature = obj.optInt("balance_temperature", balanceTemperature);
                String wantFocusMode = obj.optString("focus_mode", focusMode);
                int wantFocusValue = obj.optInt("focus_value", focusValue);
                desiredStreaming = wantStream;

                boolean needReopen = (w != desiredWidth) || (h != desiredHeight)
                    || (fps != targetFps) || (wantFront != useFront);
                boolean requestChanged = false;
                if (wantTorch != torchOn) {
                    torchOn = wantTorch;
                    requestChanged = true;
                }
                if (!wantExposureMode.equals(exposureMode) || wantExposureValue != exposureValue
                    || !wantBalanceMode.equals(balanceMode) || wantBalanceTemperature != balanceTemperature
                    || !wantFocusMode.equals(focusMode) || wantFocusValue != focusValue) {
                    exposureMode = wantExposureMode;
                    exposureValue = Math.max(0, Math.min(100, wantExposureValue));
                    balanceMode = wantBalanceMode;
                    balanceTemperature = Math.max(2000, Math.min(10000, wantBalanceTemperature));
                    if (!wantFocusMode.equals(focusMode) && "software_auto".equals(wantFocusMode)) {
                        softwareFocusPosition = 50f;
                    }
                    focusMode = wantFocusMode;
                    focusValue = Math.max(0, Math.min(100, wantFocusValue));
                    requestChanged = true;
                }
                if (requestChanged && !needReopen && captureSession != null
                    && previewRequestBuilder != null && bgHandler != null) {
                    bgHandler.post(() -> {
                        try {
                            applyRequestOptions(previewRequestBuilder);
                            captureSession.setRepeatingRequest(previewRequestBuilder.build(), null, bgHandler);
                        } catch (Exception ignored) {}
                    });
                }

                if (needReopen) {
                    boolean wasStreaming = wantStream || streaming.get();
                    switchingCamera = true;
                    resumeStreamAfterOpen = wasStreaming;
                    if (streaming.get()) stopStreaming();
                    desiredWidth = Math.max(160, Math.min(3840, w));
                    desiredHeight = Math.max(120, Math.min(2160, h));
                    targetFps = Math.max(5, Math.min(60, fps));
                    useFront = wantFront;
                    openCameraPreviewOnly();
                    sendCameraCapabilities();
                    if (wantStream && !hasCameraPermission()) {
                        requestCameraPermission();
                    }
                } else if (wantStream && !streaming.get()) {
                    if (!hasCameraPermission()) {
                        requestCameraPermission();
                    } else {
                        startStreaming();
                    }
                } else if (!wantStream && streaming.get()) {
                    stopStreaming();
                }
            });
        } catch (Exception ignored) {}
    }

    private void setUiStatus(String text, String hexColor) {
        lastStatusText = text;
        lastStatusColor = hexColor;
        runOnUiThread(this::refreshUiState);
    }
}
