#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <objbase.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfobjects.h>
#include <mfvirtualcamera.h>
#include <mferror.h>
#include <mftransform.h>
#include <ks.h>
#include <ksmedia.h>
#include <devicetopology.h>
#include <propvarutil.h>
#include <uuids.h>
#include <wrl/client.h>
#include <atomic>
#include <algorithm>
#include <cstring>
#include <mutex>
#include <thread>
#include <vector>

#pragma comment(lib, "mfplat.lib")
#pragma comment(lib, "mfuuid.lib")
#pragma comment(lib, "mfsensorgroup.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "advapi32.lib")

using Microsoft::WRL::ComPtr;

static const GUID CLSID_LKamVCam = {
    0x8e6a1d44, 0x2c3b, 0x4f6a, {0x9d, 0x1e, 0x7a, 0x5b, 0x3c, 0x9f, 0x2e, 0x10}};
static const GUID kProvideAssociatedSources = {
    0xf0273718, 0x4a4d, 0x4ac5, {0xa1, 0x5d, 0x30, 0x5e, 0xb5, 0xe9, 0x06, 0x67}};
static const GUID kFrameServerClientPid = {
    0x5f8d322e, 0x0fe4, 0x43e4, {0x9e, 0x50, 0xd8, 0x3e, 0xcd, 0x9f, 0xc2, 0xb8}};
static const GUID kIidIKsControl = {
    0x28f54685, 0x06fd, 0x11d2, {0xb2, 0x7a, 0x00, 0xa0, 0xc9, 0x22, 0x31, 0x96}};

static constexpr UINT kFrameWidth = 1280;
static constexpr UINT kFrameHeight = 720;
static constexpr UINT kFrameFps = 30;
static constexpr DWORD kFrameBytes = kFrameWidth * kFrameHeight * 4;
static constexpr LPCWSTR kPipeName = L"\\\\.\\pipe\\lkam_vcam_frames";
static constexpr DWORD kHeaderBytes = 16;

static HMODULE g_module = nullptr;

struct FrameStore {
    std::mutex lock;
    std::vector<uint8_t> frame;
    uint64_t seq = 0;
    std::thread reader;
    std::atomic<bool> running{false};

    FrameStore() : frame(kFrameBytes, 0) {}

    ~FrameStore() { Stop(); }

    void Start() {
        bool expected = false;
        if (!running.compare_exchange_strong(expected, true)) return;
        if (reader.joinable()) reader.join();
        reader = std::thread([this] { ReaderLoop(); });
    }

    void Stop() {
        running = false;
        if (reader.joinable()) reader.join();
    }

    void ReaderLoop() {
        while (running.load()) {
            HANDLE pipe = CreateFileW(
                kPipeName, GENERIC_READ, 0, nullptr, OPEN_EXISTING, 0, nullptr);
            if (pipe == INVALID_HANDLE_VALUE) {
                Sleep(50);
                continue;
            }
            std::vector<uint8_t> pending;
            pending.reserve(65536);
            while (running.load()) {
                DWORD available = 0;
                if (!PeekNamedPipe(pipe, nullptr, 0, nullptr, &available, nullptr)) {
                    break;
                }
                if (available == 0) {
                    Sleep(1);
                    continue;
                }
                uint8_t chunk[65536];
                DWORD toRead = std::min<DWORD>(available, sizeof(chunk));
                DWORD read = 0;
                if (!ReadFile(pipe, chunk, toRead, &read, nullptr) || read == 0) {
                    break;
                }
                pending.insert(pending.end(), chunk, chunk + read);
                size_t offset = 0;
                while (pending.size() - offset >= kHeaderBytes) {
                    uint32_t w = 0;
                    uint32_t h = 0;
                    std::memcpy(&w, pending.data() + offset, 4);
                    std::memcpy(&h, pending.data() + offset + 4, 4);
                    if (w != kFrameWidth || h != kFrameHeight) {
                        offset = pending.size();
                        break;
                    }
                    size_t total = kHeaderBytes + kFrameBytes;
                    if (pending.size() - offset < total) break;
                    {
                        std::lock_guard<std::mutex> guard(lock);
                        std::memcpy(
                            frame.data(), pending.data() + offset + kHeaderBytes, kFrameBytes);
                        seq++;
                    }
                    offset += total;
                }
                if (offset > 0) {
                    pending.erase(pending.begin(), pending.begin() + offset);
                }
            }
            CloseHandle(pipe);
        }
    }

    bool GetLatest(std::vector<uint8_t>& out) {
        std::lock_guard<std::mutex> guard(lock);
        if (seq == 0) return false;
        out = frame;
        return true;
    }
};

static FrameStore g_frames;

static void FillBlack(std::vector<uint8_t>& frame) {
    frame.assign(kFrameBytes, 0);
}

static void ConvertBGRAtoNV12(
    const uint8_t* src, uint8_t* dst, UINT width, UINT height) {
    uint8_t* yPlane = dst;
    uint8_t* uvPlane = dst + width * height;
    for (UINT y = 0; y < height; y += 2) {
        const uint8_t* row0 = src + static_cast<size_t>(y) * width * 4;
        const uint8_t* row1 = src + static_cast<size_t>(y + 1) * width * 4;
        for (UINT x = 0; x < width; x += 2) {
            const uint8_t* p00 = row0 + x * 4;
            const uint8_t* p01 = p00 + 4;
            const uint8_t* p10 = row1 + x * 4;
            const uint8_t* p11 = p10 + 4;
            int b00 = p00[0], g00 = p00[1], r00 = p00[2];
            int b01 = p01[0], g01 = p01[1], r01 = p01[2];
            int b10 = p10[0], g10 = p10[1], r10 = p10[2];
            int b11 = p11[0], g11 = p11[1], r11 = p11[2];
            int y00 = ((66 * r00 + 129 * g00 + 25 * b00 + 128) >> 8) + 16;
            int y01 = ((66 * r01 + 129 * g01 + 25 * b01 + 128) >> 8) + 16;
            int y10 = ((66 * r10 + 129 * g10 + 25 * b10 + 128) >> 8) + 16;
            int y11 = ((66 * r11 + 129 * g11 + 25 * b11 + 128) >> 8) + 16;
            yPlane[static_cast<size_t>(y) * width + x] = static_cast<uint8_t>(y00);
            yPlane[static_cast<size_t>(y) * width + x + 1] = static_cast<uint8_t>(y01);
            yPlane[static_cast<size_t>(y + 1) * width + x] = static_cast<uint8_t>(y10);
            yPlane[static_cast<size_t>(y + 1) * width + x + 1] = static_cast<uint8_t>(y11);
            int rAvg = (r00 + r01 + r10 + r11) / 4;
            int gAvg = (g00 + g01 + g10 + g11) / 4;
            int bAvg = (b00 + b01 + b10 + b11) / 4;
            int u = ((-38 * rAvg - 74 * gAvg + 112 * bAvg + 128) >> 8) + 128;
            int v = ((112 * rAvg - 94 * gAvg - 18 * bAvg + 128) >> 8) + 128;
            size_t uvIndex = static_cast<size_t>(y / 2) * width + x;
            uvPlane[uvIndex] = static_cast<uint8_t>(std::clamp(u, 0, 255));
            uvPlane[uvIndex + 1] = static_cast<uint8_t>(std::clamp(v, 0, 255));
        }
    }
}

template <typename Iface>
class AttributesBase : public Iface {
protected:
    ComPtr<IMFAttributes> attributes;

    AttributesBase() {
        MFCreateAttributes(attributes.GetAddressOf(), 0);
    }

public:
    STDMETHODIMP GetItem(REFGUID k, PROPVARIANT* v) override {
        return attributes->GetItem(k, v);
    }
    STDMETHODIMP GetItemType(REFGUID k, MF_ATTRIBUTE_TYPE* t) override {
        return attributes->GetItemType(k, t);
    }
    STDMETHODIMP CompareItem(REFGUID k, REFPROPVARIANT v, BOOL* r) override {
        return attributes->CompareItem(k, v, r);
    }
    STDMETHODIMP Compare(IMFAttributes* a, MF_ATTRIBUTES_MATCH_TYPE m, BOOL* r) override {
        return attributes->Compare(a, m, r);
    }
    STDMETHODIMP GetUINT32(REFGUID k, UINT32* v) override {
        return attributes->GetUINT32(k, v);
    }
    STDMETHODIMP GetUINT64(REFGUID k, UINT64* v) override {
        return attributes->GetUINT64(k, v);
    }
    STDMETHODIMP GetDouble(REFGUID k, double* v) override {
        return attributes->GetDouble(k, v);
    }
    STDMETHODIMP GetGUID(REFGUID k, GUID* v) override {
        return attributes->GetGUID(k, v);
    }
    STDMETHODIMP GetStringLength(REFGUID k, UINT32* l) override {
        return attributes->GetStringLength(k, l);
    }
    STDMETHODIMP GetString(REFGUID k, LPWSTR v, UINT32 s, UINT32* l) override {
        return attributes->GetString(k, v, s, l);
    }
    STDMETHODIMP GetAllocatedString(REFGUID k, LPWSTR* v, UINT32* l) override {
        return attributes->GetAllocatedString(k, v, l);
    }
    STDMETHODIMP GetBlobSize(REFGUID k, UINT32* s) override {
        return attributes->GetBlobSize(k, s);
    }
    STDMETHODIMP GetBlob(REFGUID k, UINT8* b, UINT32 s, UINT32* o) override {
        return attributes->GetBlob(k, b, s, o);
    }
    STDMETHODIMP GetAllocatedBlob(REFGUID k, UINT8** b, UINT32* s) override {
        return attributes->GetAllocatedBlob(k, b, s);
    }
    STDMETHODIMP GetUnknown(REFGUID k, REFIID i, LPVOID* v) override {
        return attributes->GetUnknown(k, i, v);
    }
    STDMETHODIMP SetItem(REFGUID k, REFPROPVARIANT v) override {
        return attributes->SetItem(k, v);
    }
    STDMETHODIMP DeleteItem(REFGUID k) override { return attributes->DeleteItem(k); }
    STDMETHODIMP DeleteAllItems() override { return attributes->DeleteAllItems(); }
    STDMETHODIMP SetUINT32(REFGUID k, UINT32 v) override {
        return attributes->SetUINT32(k, v);
    }
    STDMETHODIMP SetUINT64(REFGUID k, UINT64 v) override {
        return attributes->SetUINT64(k, v);
    }
    STDMETHODIMP SetDouble(REFGUID k, double v) override {
        return attributes->SetDouble(k, v);
    }
    STDMETHODIMP SetGUID(REFGUID k, REFGUID v) override {
        return attributes->SetGUID(k, v);
    }
    STDMETHODIMP SetString(REFGUID k, LPCWSTR v) override {
        return attributes->SetString(k, v);
    }
    STDMETHODIMP SetBlob(REFGUID k, const UINT8* b, UINT32 s) override {
        return attributes->SetBlob(k, b, s);
    }
    STDMETHODIMP SetUnknown(REFGUID k, IUnknown* v) override {
        return attributes->SetUnknown(k, v);
    }
    STDMETHODIMP LockStore() override { return attributes->LockStore(); }
    STDMETHODIMP UnlockStore() override { return attributes->UnlockStore(); }
    STDMETHODIMP GetCount(UINT32* c) override { return attributes->GetCount(c); }
    STDMETHODIMP GetItemByIndex(UINT32 i, GUID* k, PROPVARIANT* v) override {
        return attributes->GetItemByIndex(i, k, v);
    }
    STDMETHODIMP CopyAllItems(IMFAttributes* d) override {
        return attributes->CopyAllItems(d);
    }
    HRESULT SerializeToStream(DWORD o, IStream* s) {
        return MFSerializeAttributesToStream(attributes.Get(), o, s);
    }
    HRESULT DeserializeFromStream(DWORD o, IStream* s) {
        return MFDeserializeAttributesFromStream(attributes.Get(), o, s);
    }
    HRESULT GetRatio(REFGUID k, UINT32* n, UINT32* d) {
        return MFGetAttributeRatio(attributes.Get(), k, n, d);
    }
    HRESULT SetRatio(REFGUID k, UINT32 n, UINT32 d) {
        return MFSetAttributeRatio(attributes.Get(), k, n, d);
    }
    HRESULT GetSize(REFGUID k, UINT32* w, UINT32* h) {
        return MFGetAttributeSize(attributes.Get(), k, w, h);
    }
    HRESULT SetSize(REFGUID k, UINT32 w, UINT32 h) {
        return MFSetAttributeSize(attributes.Get(), k, w, h);
    }
};

class MediaSource;

class MediaStream
    : public AttributesBase<IMFAttributes>,
      public IMFMediaStream2,
      public IKsControl {
public:
    MediaStream() = default;
    ~MediaStream() { Shutdown(); }

    HRESULT Initialize(IMFMediaSource* source, int index) {
        source_ = source;
        index_ = index;
        SetGUID(MF_DEVICESTREAM_STREAM_CATEGORY, PINNAME_VIDEO_CAPTURE);
        SetUINT32(MF_DEVICESTREAM_STREAM_ID, static_cast<UINT32>(index));
        SetUINT32(MF_DEVICESTREAM_FRAMESERVER_SHARED, 1);
        SetUINT32(
            MF_DEVICESTREAM_ATTRIBUTE_FRAMESOURCE_TYPES,
            static_cast<UINT32>(MFFrameSourceTypes_Color));
        MFCreateEventQueue(queue_.GetAddressOf());

        ComPtr<IMFMediaType> rgb;
        MFCreateMediaType(rgb.GetAddressOf());
        rgb->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Video);
        rgb->SetGUID(MF_MT_SUBTYPE, MFVideoFormat_RGB32);
        MFSetAttributeSize(rgb.Get(), MF_MT_FRAME_SIZE, kFrameWidth, kFrameHeight);
        rgb->SetUINT32(MF_MT_DEFAULT_STRIDE, kFrameWidth * 4);
        rgb->SetUINT32(MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive);
        rgb->SetUINT32(MF_MT_ALL_SAMPLES_INDEPENDENT, TRUE);
        MFSetAttributeRatio(rgb.Get(), MF_MT_FRAME_RATE, kFrameFps, 1);
        rgb->SetUINT32(MF_MT_AVG_BITRATE, kFrameWidth * kFrameHeight * 4 * 8 * kFrameFps);
        MFSetAttributeRatio(rgb.Get(), MF_MT_PIXEL_ASPECT_RATIO, 1, 1);

        ComPtr<IMFMediaType> nv12;
        MFCreateMediaType(nv12.GetAddressOf());
        nv12->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Video);
        nv12->SetGUID(MF_MT_SUBTYPE, MFVideoFormat_NV12);
        MFSetAttributeSize(nv12.Get(), MF_MT_FRAME_SIZE, kFrameWidth, kFrameHeight);
        nv12->SetUINT32(MF_MT_DEFAULT_STRIDE, kFrameWidth);
        nv12->SetUINT32(MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive);
        nv12->SetUINT32(MF_MT_ALL_SAMPLES_INDEPENDENT, TRUE);
        MFSetAttributeRatio(nv12.Get(), MF_MT_FRAME_RATE, kFrameFps, 1);
        nv12->SetUINT32(
            MF_MT_AVG_BITRATE, kFrameWidth * kFrameHeight * 3 / 2 * 8 * kFrameFps);
        MFSetAttributeRatio(nv12.Get(), MF_MT_PIXEL_ASPECT_RATIO, 1, 1);

        IMFMediaType* types[2] = {rgb.Get(), nv12.Get()};
        HRESULT hr = MFCreateStreamDescriptor(static_cast<DWORD>(index), 2, types, descriptor_.GetAddressOf());
        if (FAILED(hr)) return hr;
        ComPtr<IMFMediaTypeHandler> handler;
        hr = descriptor_->GetMediaTypeHandler(handler.GetAddressOf());
        if (FAILED(hr)) return hr;
        return handler->SetCurrentMediaType(rgb.Get());
    }

    HRESULT Start(IMFMediaType* type) {
        if (!queue_) return MF_E_SHUTDOWN;
        if (type) {
            type->GetGUID(MF_MT_SUBTYPE, &format_);
        }
        if (allocator_) {
            HRESULT hr = allocator_->InitializeSampleAllocator(10, type);
            if (FAILED(hr)) return hr;
        }
        g_frames.Start();
        state_ = MF_STREAM_STATE_RUNNING;
        return queue_->QueueEventParamVar(MEStreamStarted, GUID_NULL, S_OK, nullptr);
    }

    HRESULT Stop() {
        if (!queue_) return MF_E_SHUTDOWN;
        if (allocator_) {
            allocator_->UninitializeSampleAllocator();
        }
        g_frames.Stop();
        state_ = MF_STREAM_STATE_STOPPED;
        return queue_->QueueEventParamVar(MEStreamStopped, GUID_NULL, S_OK, nullptr);
    }

    void Shutdown() {
        if (queue_) {
            g_frames.Stop();
            queue_->Shutdown();
            queue_.Reset();
        }
        descriptor_.Reset();
        source_ = nullptr;
        allocator_.Reset();
        attributes.Reset();
    }

    HRESULT SetAllocator(IUnknown* allocator) {
        if (!allocator) return E_POINTER;
        allocator_.Reset();
        return allocator->QueryInterface(IID_PPV_ARGS(allocator_.GetAddressOf()));
    }

    MFSampleAllocatorUsage GetAllocatorUsage() {
        return MFSampleAllocatorUsage_UsesProvidedAllocator;
    }

    HRESULT CreateSample(ComPtr<IMFSample>& sample, DWORD size) {
        if (allocator_) {
            return allocator_->AllocateSample(sample.GetAddressOf());
        }
        ComPtr<IMFMediaBuffer> buffer;
        HRESULT hr = MFCreateMemoryBuffer(size, buffer.GetAddressOf());
        if (FAILED(hr)) return hr;
        hr = MFCreateSample(sample.GetAddressOf());
        if (FAILED(hr)) return hr;
        return sample->AddBuffer(buffer.Get());
    }

    std::atomic<ULONG> refCount{1};
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override;
    STDMETHODIMP_(ULONG) AddRef() override { return ++refCount; }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG count = --refCount;
        if (count == 0) delete this;
        return count;
    }

    STDMETHODIMP BeginGetEvent(IMFAsyncCallback* cb, IUnknown* state) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->BeginGetEvent(cb, state);
    }
    STDMETHODIMP EndGetEvent(IMFAsyncResult* result, IMFMediaEvent** event) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->EndGetEvent(result, event);
    }
    STDMETHODIMP GetEvent(DWORD flags, IMFMediaEvent** event) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->GetEvent(flags, event);
    }
    STDMETHODIMP QueueEvent(
        MediaEventType type, REFGUID extended, HRESULT status,
        const PROPVARIANT* value) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->QueueEventParamVar(type, extended, status, value);
    }
    STDMETHODIMP GetMediaSource(IMFMediaSource** source) override {
        if (!source) return E_POINTER;
        *source = nullptr;
        if (!source_) return MF_E_SHUTDOWN;
        return source_->QueryInterface(IID_PPV_ARGS(source));
    }
    STDMETHODIMP GetStreamDescriptor(IMFStreamDescriptor** descriptor) override {
        if (!descriptor) return E_POINTER;
        *descriptor = nullptr;
        if (!descriptor_) return MF_E_SHUTDOWN;
        return descriptor_.CopyTo(descriptor);
    }
    STDMETHODIMP RequestSample(IUnknown* token) override;
    STDMETHODIMP SetStreamState(MF_STREAM_STATE value) override {
        if (state_ == value) return S_OK;
        switch (value) {
            case MF_STREAM_STATE_PAUSED:
                if (state_ != MF_STREAM_STATE_RUNNING) return MF_E_INVALID_STATE_TRANSITION;
                state_ = value;
                return S_OK;
            case MF_STREAM_STATE_RUNNING:
                return Start(nullptr);
            case MF_STREAM_STATE_STOPPED:
                return Stop();
            default:
                return MF_E_INVALID_STATE_TRANSITION;
        }
    }
    STDMETHODIMP GetStreamState(MF_STREAM_STATE* value) override {
        if (!value) return E_POINTER;
        *value = state_;
        return S_OK;
    }

    STDMETHODIMP_(NTSTATUS) KsProperty(
        PKSPROPERTY, ULONG, LPVOID, ULONG, ULONG* bytesReturned) override {
        if (!bytesReturned) return static_cast<NTSTATUS>(E_POINTER);
        *bytesReturned = 0;
        return HRESULT_FROM_WIN32(ERROR_SET_NOT_FOUND);
    }
    STDMETHODIMP_(NTSTATUS) KsMethod(
        PKSMETHOD, ULONG, LPVOID, ULONG, ULONG* bytesReturned) override {
        if (!bytesReturned) return static_cast<NTSTATUS>(E_POINTER);
        *bytesReturned = 0;
        return HRESULT_FROM_WIN32(ERROR_SET_NOT_FOUND);
    }
    STDMETHODIMP_(NTSTATUS) KsEvent(
        PKSEVENT, ULONG, LPVOID, ULONG, ULONG* bytesReturned) override {
        if (!bytesReturned) return static_cast<NTSTATUS>(E_POINTER);
        *bytesReturned = 0;
        return HRESULT_FROM_WIN32(ERROR_SET_NOT_FOUND);
    }

private:
    std::mutex lock_;
    IMFMediaSource* source_ = nullptr;
    int index_ = 0;
    MF_STREAM_STATE state_ = MF_STREAM_STATE_STOPPED;
    GUID format_ = GUID_NULL;
    ComPtr<IMFStreamDescriptor> descriptor_;
    ComPtr<IMFMediaEventQueue> queue_;
    ComPtr<IMFVideoSampleAllocatorEx> allocator_;
};

STDMETHODIMP MediaStream::QueryInterface(REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (riid == IID_IUnknown || riid == IID_IMFAttributes) {
        *ppv = static_cast<IMFAttributes*>(this);
    } else if (riid == IID_IMFMediaEventGenerator) {
        *ppv = static_cast<IMFMediaEventGenerator*>(static_cast<IMFMediaStream2*>(this));
    } else if (riid == IID_IMFMediaStream || riid == IID_IMFMediaStream2) {
        *ppv = static_cast<IMFMediaStream2*>(this);
    } else if (riid == kIidIKsControl) {
        *ppv = static_cast<IKsControl*>(this);
    } else {
        return E_NOINTERFACE;
    }
    AddRef();
    return S_OK;
}

STDMETHODIMP MediaStream::RequestSample(IUnknown* token) {
    std::lock_guard<std::mutex> guard(lock_);
    if (!queue_) return MF_E_SHUTDOWN;
    DWORD bufferSize = (format_ == MFVideoFormat_NV12)
        ? kFrameWidth * kFrameHeight * 3 / 2
        : kFrameBytes;
    ComPtr<IMFSample> sample;
    HRESULT hr = CreateSample(sample, bufferSize);
    if (FAILED(hr)) return hr;

    std::vector<uint8_t> frame;
    if (!g_frames.GetLatest(frame)) {
        FillBlack(frame);
    }
    ComPtr<IMFMediaBuffer> buffer;
    hr = sample->GetBufferByIndex(0, buffer.GetAddressOf());
    if (FAILED(hr)) return hr;
    BYTE* data = nullptr;
    DWORD maxLength = 0;
    DWORD currentLength = 0;
    hr = buffer->Lock(&data, &maxLength, &currentLength);
    if (FAILED(hr)) return hr;
    if (bufferSize > maxLength) {
        buffer->Unlock();
        return E_FAIL;
    }
    if (format_ == MFVideoFormat_NV12) {
        ConvertBGRAtoNV12(frame.data(), data, kFrameWidth, kFrameHeight);
    } else {
        std::memcpy(data, frame.data(), kFrameBytes);
    }
    buffer->Unlock();
    buffer->SetCurrentLength(bufferSize);
    sample->SetSampleTime(MFGetSystemTime());
    sample->SetSampleDuration(10000000 / kFrameFps);
    if (token) {
        sample->SetUnknown(MFSampleExtension_Token, token);
    }
    return queue_->QueueEventParamUnk(MEMediaSample, GUID_NULL, S_OK, sample.Get());
}

class MediaSource
    : public AttributesBase<IMFAttributes>,
      public IMFMediaSourceEx,
      public IMFGetService,
      public IKsControl,
      public IMFSampleAllocatorControl {
public:
    MediaSource() {
        stream_.Attach(new MediaStream());
        stream_->Initialize(this, 0);
        Initialize();
    }

    std::atomic<ULONG> refCount{1};
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override;
    STDMETHODIMP_(ULONG) AddRef() override { return ++refCount; }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG count = --refCount;
        if (count == 0) delete this;
        return count;
    }

    HRESULT Initialize() {
        ComPtr<IMFSensorProfileCollection> collection;
        MFCreateSensorProfileCollection(collection.GetAddressOf());
        if (collection) {
            ComPtr<IMFSensorProfile> profile;
            if (SUCCEEDED(MFCreateSensorProfile(KSCAMERAPROFILE_Legacy, 0, nullptr, profile.GetAddressOf()))) {
                profile->AddProfileFilter(0, L"((RES==;FRT<=30,1;SUT==))");
                collection->AddProfile(profile.Get());
            }
            profile.Reset();
            if (SUCCEEDED(MFCreateSensorProfile(KSCAMERAPROFILE_HighFrameRate, 0, nullptr, profile.GetAddressOf()))) {
                profile->AddProfileFilter(0, L"((RES==;FRT>=60,1;SUT==))");
                collection->AddProfile(profile.Get());
            }
            SetUnknown(MF_DEVICEMFT_SENSORPROFILE_COLLECTION, collection.Get());
        }

        ComPtr<IMFStreamDescriptor> streamDesc;
        if (FAILED(stream_->GetStreamDescriptor(streamDesc.GetAddressOf()))) {
            return E_FAIL;
        }
        IMFStreamDescriptor* descs[1] = {streamDesc.Get()};
        MFCreatePresentationDescriptor(1, descs, descriptor_.GetAddressOf());
        MFCreateEventQueue(queue_.GetAddressOf());
        return S_OK;
    }

    STDMETHODIMP BeginGetEvent(IMFAsyncCallback* cb, IUnknown* state) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->BeginGetEvent(cb, state);
    }
    STDMETHODIMP EndGetEvent(IMFAsyncResult* result, IMFMediaEvent** event) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->EndGetEvent(result, event);
    }
    STDMETHODIMP GetEvent(DWORD flags, IMFMediaEvent** event) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->GetEvent(flags, event);
    }
    STDMETHODIMP QueueEvent(
        MediaEventType type, REFGUID extended, HRESULT status,
        const PROPVARIANT* value) override {
        if (!queue_) return MF_E_SHUTDOWN;
        return queue_->QueueEventParamVar(type, extended, status, value);
    }

    STDMETHODIMP CreatePresentationDescriptor(IMFPresentationDescriptor** pd) override {
        if (!pd) return E_POINTER;
        *pd = nullptr;
        if (!descriptor_) return MF_E_SHUTDOWN;
        return descriptor_->Clone(pd);
    }
    STDMETHODIMP GetCharacteristics(DWORD* characteristics) override {
        if (!characteristics) return E_POINTER;
        *characteristics = MFMEDIASOURCE_IS_LIVE;
        return S_OK;
    }
    STDMETHODIMP Pause() override { return MF_E_INVALID_STATE_TRANSITION; }
    STDMETHODIMP Shutdown() override {
        if (!queue_) return MF_E_SHUTDOWN;
        queue_->Shutdown();
        queue_.Reset();
        if (stream_) stream_->Shutdown();
        descriptor_.Reset();
        attributes.Reset();
        return S_OK;
    }
    STDMETHODIMP Start(
        IMFPresentationDescriptor* pd, const GUID* timeFormat,
        const PROPVARIANT* startPosition) override {
        if (!pd || !startPosition) return E_POINTER;
        if (timeFormat && *timeFormat != GUID_NULL) return E_INVALIDARG;
        if (!queue_ || !descriptor_) return MF_E_SHUTDOWN;
        DWORD count = 0;
        HRESULT hr = pd->GetStreamDescriptorCount(&count);
        if (FAILED(hr)) return hr;
        if (count != 1) return E_INVALIDARG;
        for (DWORD i = 0; i < count; i++) {
            BOOL selected = FALSE;
            ComPtr<IMFStreamDescriptor> desc;
            hr = pd->GetStreamDescriptorByIndex(i, &selected, desc.GetAddressOf());
            if (FAILED(hr)) return hr;
            DWORD id = 0;
            desc->GetStreamIdentifier(&id);
            if (id != 0) return E_FAIL;
            BOOL thisSelected = FALSE;
            ComPtr<IMFStreamDescriptor> thisDesc;
            hr = descriptor_->GetStreamDescriptorByIndex(0, &thisSelected, thisDesc.GetAddressOf());
            if (FAILED(hr)) return hr;
            MF_STREAM_STATE state = MF_STREAM_STATE_STOPPED;
            stream_->GetStreamState(&state);
            bool shouldSelect = selected || state != MF_STREAM_STATE_STOPPED;
            if (selected && state == MF_STREAM_STATE_STOPPED) shouldSelect = true;
            if (shouldSelect) {
                if (!thisSelected) {
                    descriptor_->SelectStream(0);
                    ComPtr<IUnknown> unk;
                    stream_.As(&unk);
                    queue_->QueueEventParamUnk(MENewStream, GUID_NULL, S_OK, unk.Get());
                }
                ComPtr<IMFMediaTypeHandler> handler;
                ComPtr<IMFMediaType> type;
                hr = desc->GetMediaTypeHandler(handler.GetAddressOf());
                if (FAILED(hr)) return hr;
                hr = handler->GetCurrentMediaType(type.GetAddressOf());
                if (FAILED(hr)) return hr;
                stream_->Start(type.Get());
            }
        }
        PROPVARIANT time;
        PropVariantInit(&time);
        time.vt = VT_I8;
        time.hVal.QuadPart = MFGetSystemTime();
        hr = queue_->QueueEventParamVar(MESourceStarted, GUID_NULL, S_OK, &time);
        PropVariantClear(&time);
        return hr;
    }
    STDMETHODIMP Stop() override {
        if (!queue_ || !descriptor_) return MF_E_SHUTDOWN;
        stream_->Stop();
        descriptor_->DeselectStream(0);
        PROPVARIANT time;
        PropVariantInit(&time);
        time.vt = VT_I8;
        time.hVal.QuadPart = MFGetSystemTime();
        HRESULT hr = queue_->QueueEventParamVar(MESourceStopped, GUID_NULL, S_OK, &time);
        PropVariantClear(&time);
        return hr;
    }

    STDMETHODIMP GetSourceAttributes(IMFAttributes** attributesOut) override {
        if (!attributesOut) return E_POINTER;
        *attributesOut = nullptr;
        return QueryInterface(IID_PPV_ARGS(attributesOut));
    }
    STDMETHODIMP GetStreamAttributes(
        DWORD streamId, IMFAttributes** attributesOut) override {
        if (!attributesOut) return E_POINTER;
        *attributesOut = nullptr;
        if (streamId != 0) return E_FAIL;
        return stream_.CopyTo(attributesOut);
    }
    STDMETHODIMP SetD3DManager(IUnknown*) override { return S_OK; }

    STDMETHODIMP GetService(REFGUID, REFIID, LPVOID* ppv) override {
        if (ppv) *ppv = nullptr;
        return MF_E_UNSUPPORTED_SERVICE;
    }

    STDMETHODIMP SetDefaultAllocator(DWORD streamId, IUnknown* allocator) override {
        if (!allocator) return E_POINTER;
        if (streamId != 0) return E_FAIL;
        return stream_->SetAllocator(allocator);
    }
    STDMETHODIMP GetAllocatorUsage(
        DWORD streamId, DWORD* inputStreamId, MFSampleAllocatorUsage* usage) override {
        if (!inputStreamId || !usage) return E_POINTER;
        if (streamId != 0) return E_FAIL;
        *inputStreamId = streamId;
        *usage = stream_->GetAllocatorUsage();
        return S_OK;
    }

    STDMETHODIMP_(NTSTATUS) KsProperty(
        PKSPROPERTY, ULONG, LPVOID, ULONG, ULONG* bytesReturned) override {
        if (!bytesReturned) return static_cast<NTSTATUS>(E_POINTER);
        *bytesReturned = 0;
        return HRESULT_FROM_WIN32(ERROR_SET_NOT_FOUND);
    }
    STDMETHODIMP_(NTSTATUS) KsMethod(
        PKSMETHOD, ULONG, LPVOID, ULONG, ULONG* bytesReturned) override {
        if (!bytesReturned) return static_cast<NTSTATUS>(E_POINTER);
        *bytesReturned = 0;
        return HRESULT_FROM_WIN32(ERROR_SET_NOT_FOUND);
    }
    STDMETHODIMP_(NTSTATUS) KsEvent(
        PKSEVENT, ULONG, LPVOID, ULONG, ULONG* bytesReturned) override {
        if (!bytesReturned) return static_cast<NTSTATUS>(E_POINTER);
        *bytesReturned = 0;
        return HRESULT_FROM_WIN32(ERROR_SET_NOT_FOUND);
    }

private:
    ComPtr<MediaStream> stream_;
    ComPtr<IMFMediaEventQueue> queue_;
    ComPtr<IMFPresentationDescriptor> descriptor_;
};

STDMETHODIMP MediaSource::QueryInterface(REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (riid == IID_IUnknown || riid == IID_IMFAttributes) {
        *ppv = static_cast<IMFAttributes*>(this);
    } else if (riid == IID_IMFMediaEventGenerator) {
        *ppv = static_cast<IMFMediaEventGenerator*>(static_cast<IMFMediaSourceEx*>(this));
    } else if (riid == IID_IMFMediaSource || riid == IID_IMFMediaSourceEx) {
        *ppv = static_cast<IMFMediaSourceEx*>(this);
    } else if (riid == IID_IMFGetService) {
        *ppv = static_cast<IMFGetService*>(this);
    } else if (riid == kIidIKsControl) {
        *ppv = static_cast<IKsControl*>(this);
    } else if (riid == IID_IMFSampleAllocatorControl) {
        *ppv = static_cast<IMFSampleAllocatorControl*>(this);
    } else {
        return E_NOINTERFACE;
    }
    AddRef();
    return S_OK;
}

class Activator : public AttributesBase<IMFActivate> {
public:
    Activator() {
        SetUINT32(kProvideAssociatedSources, 1);
        SetGUID(MFT_TRANSFORM_CLSID_Attribute, CLSID_LKamVCam);
        source_.Attach(new MediaSource());
    }

    std::atomic<ULONG> refCount{1};
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IMFActivate || riid == IID_IMFAttributes) {
            *ppv = static_cast<IMFActivate*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return ++refCount; }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG count = --refCount;
        if (count == 0) delete this;
        return count;
    }

    STDMETHODIMP ActivateObject(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        return source_->QueryInterface(riid, ppv);
    }
    STDMETHODIMP ShutdownObject() override { return S_OK; }
    STDMETHODIMP DetachObject() override {
        source_.Reset();
        return S_OK;
    }

private:
    ComPtr<IMFMediaSource> source_;
};

class ClassFactory : public IClassFactory {
public:
    std::atomic<ULONG> refCount{1};
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IClassFactory) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return ++refCount; }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG count = --refCount;
        if (count == 0) delete this;
        return count;
    }
    STDMETHODIMP CreateInstance(IUnknown* outer, REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (outer) return CLASS_E_NOAGGREGATION;
        Activator* activator = new Activator();
        if (!activator) return E_OUTOFMEMORY;
        HRESULT hr = activator->QueryInterface(riid, ppv);
        activator->Release();
        return hr;
    }
    STDMETHODIMP LockServer(BOOL) override { return S_OK; }
};

static IMFVirtualCamera* g_vcam = nullptr;
static bool g_comInitialized = false;
static DWORD g_comThreadId = 0;
static bool g_mfInitialized = false;

extern "C" __declspec(dllexport) HRESULT __stdcall LkamVCamStart(LPCWSTR friendlyName) {
    if (g_vcam) return S_OK;
    bool comInitializedHere = false;
    if (!g_comInitialized) {
        HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        if (SUCCEEDED(hr)) {
            g_comInitialized = true;
            g_comThreadId = GetCurrentThreadId();
            comInitializedHere = true;
        } else if (hr != RPC_E_CHANGED_MODE) {
            return hr;
        }
    }
    bool mfInitializedHere = false;
    if (!g_mfInitialized) {
        HRESULT hr = MFStartup(MF_VERSION);
        if (FAILED(hr)) {
            if (comInitializedHere) {
                CoUninitialize();
                g_comInitialized = false;
                g_comThreadId = 0;
            }
            return hr;
        }
        g_mfInitialized = true;
        mfInitializedHere = true;
    }
    auto rollback = [&]() {
        if (mfInitializedHere) {
            MFShutdown();
            g_mfInitialized = false;
        }
        if (comInitializedHere) {
            CoUninitialize();
            g_comInitialized = false;
            g_comThreadId = 0;
        }
    };
    wchar_t clsidString[64] = {};
    StringFromGUID2(CLSID_LKamVCam, clsidString, 64);
    ComPtr<IMFVirtualCamera> vcam;
    HRESULT hr = MFCreateVirtualCamera(
        MFVirtualCameraType_SoftwareCameraSource,
        MFVirtualCameraLifetime_Session,
        MFVirtualCameraAccess_CurrentUser,
        friendlyName,
        clsidString,
        nullptr,
        0,
        vcam.GetAddressOf());
    if (FAILED(hr)) {
        rollback();
        return hr;
    }
    hr = vcam->Start(nullptr);
    if (FAILED(hr)) {
        rollback();
        return hr;
    }
    g_vcam = vcam.Detach();
    return S_OK;
}

extern "C" __declspec(dllexport) void __stdcall LkamVCamStop() {
    g_frames.Stop();
    if (g_vcam) {
        g_vcam->Remove();
        g_vcam->Release();
        g_vcam = nullptr;
    }
    if (g_mfInitialized) {
        MFShutdown();
        g_mfInitialized = false;
    }
    if (g_comInitialized) {
        if (GetCurrentThreadId() == g_comThreadId) {
            CoUninitialize();
        }
        g_comInitialized = false;
        g_comThreadId = 0;
    }
}

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_module = module;
        DisableThreadLibraryCalls(module);
    }
    return TRUE;
}

STDAPI DllCanUnloadNow() {
    return S_OK;
}

STDAPI DllGetClassObject(REFCLSID clsid, REFIID riid, LPVOID* ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (clsid != CLSID_LKamVCam) return CLASS_E_CLASSNOTAVAILABLE;
    ClassFactory* factory = new ClassFactory();
    if (!factory) return E_OUTOFMEMORY;
    HRESULT hr = factory->QueryInterface(riid, ppv);
    factory->Release();
    return hr;
}

extern "C" __declspec(dllexport) HRESULT __stdcall DllRegisterServer() {
    wchar_t modulePath[MAX_PATH] = {};
    if (!GetModuleFileNameW(g_module, modulePath, MAX_PATH)) {
        return HRESULT_FROM_WIN32(GetLastError());
    }
    wchar_t clsidString[64] = {};
    StringFromGUID2(CLSID_LKamVCam, clsidString, 64);
    std::wstring keyPath = std::wstring(L"Software\\Classes\\CLSID\\") + clsidString +
        L"\\InProcServer32";
    HKEY key = nullptr;
    LONG result = RegCreateKeyExW(
        HKEY_LOCAL_MACHINE, keyPath.c_str(), 0, nullptr, 0, KEY_WRITE, nullptr, &key, nullptr);
    if (result != ERROR_SUCCESS) return HRESULT_FROM_WIN32(result);
    result = RegSetValueExW(
        key, nullptr, 0, REG_SZ, reinterpret_cast<const BYTE*>(modulePath),
        static_cast<DWORD>((wcslen(modulePath) + 1) * sizeof(wchar_t)));
    if (result == ERROR_SUCCESS) {
        const wchar_t* threading = L"Both";
        result = RegSetValueExW(
            key, L"ThreadingModel", 0, REG_SZ,
            reinterpret_cast<const BYTE*>(threading),
            static_cast<DWORD>((wcslen(threading) + 1) * sizeof(wchar_t)));
    }
    RegCloseKey(key);
    return result == ERROR_SUCCESS ? S_OK : HRESULT_FROM_WIN32(result);
}

extern "C" __declspec(dllexport) HRESULT __stdcall DllUnregisterServer() {
    wchar_t clsidString[64] = {};
    StringFromGUID2(CLSID_LKamVCam, clsidString, 64);
    std::wstring keyPath = std::wstring(L"Software\\Classes\\CLSID\\") + clsidString;
    LONG result = RegDeleteTreeW(HKEY_LOCAL_MACHINE, keyPath.c_str());
    return (result == ERROR_SUCCESS || result == ERROR_FILE_NOT_FOUND)
        ? S_OK
        : HRESULT_FROM_WIN32(result);
}
