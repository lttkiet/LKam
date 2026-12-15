package com.lkultility.lkam;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.SurfaceTexture;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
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
import android.view.Gravity;
import android.view.Surface;
import android.view.TextureView;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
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
                if (textureView.isAvailable()) {
                    openCameraPreviewOnly();
                }
                if (desiredStreaming && !streaming.get() && !resumeStreamAfterOpen) {
                    startStreaming();
                }
                sendCameraCapabilities();
            } else {
                desiredStreaming = false;
                setUiStatus("Camera permission denied", "#EF4444");
            }
        } else if (requestCode == REQ_BT) {
            if (granted) {
                pickBluetoothDevice();
            } else {
                setUiStatus("Bluetooth permission denied", "#EF4444");
            }
        }
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#0F1117"));
        root.setPadding(28, 36, 28, 28);

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);

        TextView title = new TextView(this);
        title.setText("LKam");
        title.setTextColor(Color.WHITE);
        title.setTextSize(20);
        LinearLayout.LayoutParams titleLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        header.addView(title, titleLp);

        statusText = new TextView(this);
        statusText.setText("Ready");
        statusText.setTextColor(Color.parseColor("#98A2B3"));
        statusText.setTextSize(14);
        header.addView(statusText);
        root.addView(header);

        statsText = new TextView(this);
        statsText.setText("Controlled by Desktop • Start Stream from PC");
        statsText.setTextColor(Color.parseColor("#98A2B3"));
        statsText.setTextSize(13);
        statsText.setPadding(0, 8, 0, 8);
        root.addView(statsText);

        techText = new TextView(this);
        techText.setTypeface(Typeface.MONOSPACE);
        techText.setTextSize(11);
        techText.setTextColor(Color.parseColor("#CBD5E1"));
        techText.setBackground(makeRoundedBg("#181B24", 16));
        techText.setPadding(20, 14, 20, 14);
        techText.setText("Transport: TCP (127.0.0.1:9000)\nEncoder  : video/avc (Surface) | Idle");
        techText.setVisibility(View.GONE);
        LinearLayout.LayoutParams techLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        techLp.setMargins(0, 0, 0, 12);
        root.addView(techText, techLp);

        textureView = new TextureView(this);
        textureView.setOnClickListener(v -> {
            if (!hasCameraPermission()) {
                requestCameraPermission();
            }
        });
        LinearLayout.LayoutParams tvLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        root.addView(textureView, tvLp);

        LinearLayout hostRow = new LinearLayout(this);
        hostRow.setOrientation(LinearLayout.HORIZONTAL);
        hostRow.setPadding(0, 14, 0, 10);

        btnMode = makeButton("USB", "#222633");
        LinearLayout.LayoutParams modeLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        modeLp.setMargins(0, 0, 10, 0);
        btnMode.setOnClickListener(v -> toggleTransportMode());
        hostRow.addView(btnMode, modeLp);

        hostInput = new EditText(this);
        hostInput.setText("127.0.0.1");
        hostInput.setHint("PC IP (127.0.0.1 for USB)");
        hostInput.setTextColor(Color.WHITE);
        hostInput.setHintTextColor(Color.GRAY);
        hostInput.setBackground(makeRoundedBg("#222633", 16));
        hostInput.setPadding(22, 16, 22, 16);
        hostInput.setInputType(InputType.TYPE_CLASS_TEXT);
        hostInput.setOnClickListener(v -> {
            if (useBluetooth) {
                pickBluetoothDevice();
            }
        });
        LinearLayout.LayoutParams hostLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        hostRow.addView(hostInput, hostLp);
        root.addView(hostRow);

        LinearLayout secRow = new LinearLayout(this);
        secRow.setOrientation(LinearLayout.HORIZONTAL);
        secRow.setPadding(0, 0, 0, 10);

        btnScreenOff = makeButton("Screen Off", "#222633");
        LinearLayout.LayoutParams screenLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        btnScreenOff.setOnClickListener(v -> setScreenOff(!screenOff));
        secRow.addView(btnScreenOff, screenLp);

        btnTechToggle = makeButton("Details", "#222633");
        LinearLayout.LayoutParams techBtnLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        techBtnLp.setMargins(10, 0, 0, 0);
        btnTechToggle.setOnClickListener(v -> {
            showTechDetails = !showTechDetails;
            techText.setVisibility(showTechDetails ? View.VISIBLE : View.GONE);
            btnTechToggle.setBackground(makeRoundedBg(showTechDetails ? "#243B6B" : "#222633", 18));
        });
        secRow.addView(btnTechToggle, techBtnLp);
        root.addView(secRow);

        screenOffOverlay = new View(this);
        screenOffOverlay.setBackgroundColor(Color.BLACK);
        screenOffOverlay.setContentDescription("Tap to wake screen");
        screenOffOverlay.setVisibility(View.GONE);
        screenOffOverlay.setOnClickListener(v -> setScreenOff(false));

        FrameLayout container = new FrameLayout(this);
        container.addView(root, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        container.addView(screenOffOverlay, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(container);
    }

    private void setScreenOff(boolean enable) {
        if (screenOff == enable) return;
        screenOff = enable;
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        View decor = getWindow().getDecorView();
        if (enable) {
            previousScreenBrightness = lp.screenBrightness;
            lp.screenBrightness = 0f;
            getWindow().setAttributes(lp);
            decor.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
            screenOffOverlay.setVisibility(View.VISIBLE);
            screenOffOverlay.bringToFront();
            btnScreenOff.setText("Screen Off: On");
        } else {
            lp.screenBrightness = previousScreenBrightness;
            getWindow().setAttributes(lp);
            decor.setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
            screenOffOverlay.setVisibility(View.GONE);
            btnScreenOff.setText("Screen Off");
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
                        runOnUiThread(() -> {
                            statsText.setText(msg);
                            techText.setText(techMsg);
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
        closeTransport();
        Thread t = drainThread;
        if (t != null && t != Thread.currentThread()) {
            try { t.join(1500); } catch (InterruptedException ignored) {}
        }
        if (t == null || !t.isAlive()) {
            drainThread = null;
            cleanupEncoderAndSocket();
        }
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
        runOnUiThread(() -> {
            statusText.setText(text);
            statusText.setTextColor(Color.parseColor(hexColor));
        });
    }
}
