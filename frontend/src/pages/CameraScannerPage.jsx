import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  Check,
  CheckCircle2,
  Crop,
  FileUp,
  Flashlight,
  RefreshCw,
  RotateCw,
  ScanLine,
  Sliders,
  Sparkles,
  Square,
  SwitchCamera,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { apiRequest, getRecordStatus, reprocessRecord } from '../api/client';
import { useAuth } from '../context/AuthContext';

const PIPELINE_STEPS = [
  'Image captured',
  'Queued for processing',
  'Reading document (OCR)',
  'Extracting clinical fields',
  'Completed',
];

export default function CameraScannerPage() {
  const { user, selectedPatientId, addToast, invalidateData } = useAuth();
  const isDoctor = user?.role === 'doctor';

  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const previewCanvasRef = useRef(null);

  // Camera state
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [facingMode, setFacingMode] = useState('environment');
  const [torchSupported, setTorchSupported] = useState(false);
  const [torchOn, setTorchOn] = useState(false);
  const [captureMode, setCaptureMode] = useState('prescription');

  // Captured Image & Processing Studio state
  const [rawImageUrl, setRawImageUrl] = useState('');
  const [processedDataUrl, setProcessedDataUrl] = useState('');
  const [showBefore, setShowBefore] = useState(false);
  const [rotation, setRotation] = useState(0);
  const [grayscale, setGrayscale] = useState(false);
  const [brightness, setBrightness] = useState(105);
  const [contrast, setContrast] = useState(115);
  const [sharpen, setSharpen] = useState(false);
  const [cropPreset, setCropPreset] = useState('full'); // full | document | center

  // Metadata & OCR Verification state
  const [docTitle, setDocTitle] = useState('');
  const [hospital, setHospital] = useState('');
  const [recordDate, setRecordDate] = useState(new Date().toISOString().slice(0, 10));
  const [pipelineStep, setPipelineStep] = useState(-1);
  const [uploadedRecord, setUploadedRecord] = useState(null);
  const [editableText, setEditableText] = useState('');
  const [entities, setEntities] = useState([]);
  const [savingVerified, setSavingVerified] = useState(false);
  const pollTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    };
  }, []);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
    setTorchOn(false);
  };

  useEffect(() => {
    return () => stopCamera();
  }, []);

  const startCamera = async (mode = facingMode) => {
    setCameraError('');
    stopCamera();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError('Browser camera API unavailable. Use the file-upload fallback below.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: mode },
          width: { ideal: 1920 },
          height: { ideal: 1080 },
        },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      const track = stream.getVideoTracks()[0];
      const caps = track?.getCapabilities ? track.getCapabilities() : {};
      setTorchSupported(Boolean(caps.torch));
      setCameraActive(true);
    } catch (err) {
      setCameraError(
        `Camera access unavailable (${err.message || 'permission denied'}). You can still upload a document photo below.`
      );
    }
  };

  const toggleTorch = async () => {
    const track = streamRef.current?.getVideoTracks()?.[0];
    if (!track || !torchSupported) return;
    try {
      const next = !torchOn;
      await track.applyConstraints({ advanced: [{ torch: next }] });
      setTorchOn(next);
    } catch {
      addToast('Torch control is not supported on this camera.', 'info');
    }
  };

  const captureFromVideo = () => {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const url = canvas.toDataURL('image/png');
    setRawImageUrl(url);
    setUploadedRecord(null);
    setPipelineStep(0);
    stopCamera();
  };

  const handleFallbackFile = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setRawImageUrl(reader.result);
      setUploadedRecord(null);
      setPipelineStep(0);
      stopCamera();
    };
    reader.readAsDataURL(file);
  };

  // Apply non-destructive Canvas enhancements + crop + rotation + sharpen
  useEffect(() => {
    if (!rawImageUrl) return;
    const img = new Image();
    img.onload = () => {
      const canvas = previewCanvasRef.current || document.createElement('canvas');
      const ctx = canvas.getContext('2d');

      // Crop calculation
      let sx = 0;
      let sy = 0;
      let sw = img.width;
      let sh = img.height;
      if (cropPreset === 'document') {
        sx = Math.round(img.width * 0.08);
        sy = Math.round(img.height * 0.08);
        sw = Math.round(img.width * 0.84);
        sh = Math.round(img.height * 0.84);
      } else if (cropPreset === 'center') {
        sx = Math.round(img.width * 0.16);
        sy = Math.round(img.height * 0.16);
        sw = Math.round(img.width * 0.68);
        sh = Math.round(img.height * 0.68);
      }

      const rotated = rotation === 90 || rotation === 270;
      canvas.width = rotated ? sh : sw;
      canvas.height = rotated ? sw : sh;

      ctx.save();
      ctx.filter = showBefore
        ? 'none'
        : `brightness(${brightness}%) contrast(${contrast}%) ${grayscale ? 'grayscale(100%)' : ''}`;
      ctx.translate(canvas.width / 2, canvas.height / 2);
      ctx.rotate((rotation * Math.PI) / 180);
      ctx.drawImage(img, sx, sy, sw, sh, -sw / 2, -sh / 2, sw, sh);
      ctx.restore();

      // Optional mild unsharp-style pixel contrast boost when sharpen is toggled
      if (sharpen && !showBefore && canvas.width * canvas.height < 3000000) {
        const imgData = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const d = imgData.data;
        for (let i = 0; i < d.length; i += 4) {
          d[i] = Math.min(255, Math.max(0, (d[i] - 128) * 1.12 + 128));
          d[i + 1] = Math.min(255, Math.max(0, (d[i + 1] - 128) * 1.12 + 128));
          d[i + 2] = Math.min(255, Math.max(0, (d[i + 2] - 128) * 1.12 + 128));
        }
        ctx.putImageData(imgData, 0, 0);
      }

      setProcessedDataUrl(canvas.toDataURL('image/png'));
    };
    img.src = rawImageUrl;
  }, [rawImageUrl, rotation, grayscale, brightness, contrast, sharpen, cropPreset, showBefore]);

  const handleConfirmAndExtract = async () => {
    if (!processedDataUrl) return;
    if (isDoctor && !selectedPatientId) {
      addToast('Please select an Active Patient in the top bar first.', 'error');
      return;
    }

    try {
      setPipelineStep(1);
      const blob = await (await fetch(processedDataUrl)).blob();
      const file = new File([blob], `scan_${captureMode}_${Date.now()}.png`, { type: 'image/png' });

      const fd = new FormData();
      fd.append('files', file);
      if (isDoctor && selectedPatientId) fd.append('patient_id', String(selectedPatientId));
      fd.append('title', docTitle.trim() || `Scanned ${captureMode.replace('_', ' ')}`);
      fd.append('category', captureMode === 'printed_document' ? 'lab_report' : captureMode);
      fd.append('record_date', recordDate);
      fd.append('hospital_or_lab', hospital.trim() || 'Camera Scan Capture');
      fd.append('run_ai', 'true');

      const res = await apiRequest('/records/upload', { method: 'POST', body: fd });
      const queuedRec = res.record;
      setUploadedRecord(queuedRec);
      setEditableText('');
      setEntities([]);
      setPipelineStep(2);

      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
      pollTimerRef.current = setInterval(async () => {
        try {
          const st = await getRecordStatus(queuedRec.id);
          if (st.processing_status === 'processing') setPipelineStep(3);
          if (['completed', 'needs_review', 'failed'].includes(st.processing_status)) {
            clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
            const fullRes = await apiRequest(`/records/${queuedRec.id}`);
            const fullRec = fullRes.record;
            setUploadedRecord(fullRec);
            setEditableText(fullRec.raw_text || '');
            setEntities(fullRec.extracted_entities || []);
            setPipelineStep(st.processing_status === 'completed' ? 4 : -1);
            invalidateData();
            if (st.processing_status === 'completed') {
              addToast('Document scanned, OCR extracted & indexed!', 'success');
            } else {
              addToast(fullRec.error_message || 'Document needs manual review.', 'error');
            }
          }
        } catch {
          // ignore transient poll errors
        }
      }, 2000);
    } catch (err) {
      addToast(err.message, 'error');
      setPipelineStep(-1);
    }
  };

  const handleRetryScan = async () => {
    if (!uploadedRecord) return;
    try {
      await reprocessRecord(uploadedRecord.id);
      setUploadedRecord((prev) => ({
        ...prev,
        processing_status: 'queued',
        error_message: '',
        status_message: 'Re-queued for OCR extraction...',
      }));
      setPipelineStep(2);
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
      pollTimerRef.current = setInterval(async () => {
        const st = await getRecordStatus(uploadedRecord.id);
        if (['completed', 'needs_review', 'failed'].includes(st.processing_status)) {
          clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
          const fullRes = await apiRequest(`/records/${uploadedRecord.id}`);
          setUploadedRecord(fullRes.record);
          setEditableText(fullRes.record.raw_text || '');
          setEntities(fullRes.record.extracted_entities || []);
          setPipelineStep(st.processing_status === 'completed' ? 4 : -1);
          invalidateData();
        }
      }, 2000);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleSaveVerification = async () => {
    if (!uploadedRecord) return;
    setSavingVerified(true);
    try {
      const res = await apiRequest('/ai/verify', {
        method: 'POST',
        body: JSON.stringify({
          record_id: uploadedRecord.id,
          raw_text: editableText,
          entities: entities.map((e) => ({
            ...e,
            verified_by_user: true,
            action: e.verified_by_user ? 'confirm' : 'edit',
          })),
          review_status: 'verified',
        }),
      });
      setUploadedRecord(res.record);
      setEntities(res.record.extracted_entities || []);
      invalidateData();
      addToast('Verified extracted fields saved to patient medical record.', 'success');
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setSavingVerified(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header + Safety Disclaimer */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            Smart Medical Document Camera Scanner
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Capture prescriptions, lab reports, and printed medical documents with live enhancement
            and OCR verification.
          </p>
        </div>

        <div className="rounded-xl bg-amber-50 border border-amber-200 px-3.5 py-2 text-xs text-amber-900 flex items-center gap-2 max-w-md">
          <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" />
          <span>
            Scanner captures documents for OCR organization only — it does not independently diagnose
            medical conditions.
          </span>
        </div>
      </div>

      {/* Mode Selector */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'prescription', label: 'Prescription' },
          { id: 'lab_report', label: 'Laboratory Report' },
          { id: 'printed_document', label: 'Printed Medical Document' },
          { id: 'imaging', label: 'Diagnostic Image' },
        ].map((m) => (
          <button
            key={m.id}
            onClick={() => setCaptureMode(m.id)}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold border transition-all cursor-pointer ${
              captureMode === m.id
                ? 'bg-slate-900 text-white border-slate-900 shadow-xs'
                : 'bg-white text-slate-700 border-slate-200 hover:border-teal-400'
            }`}
          >
            {m.label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Live Camera / Image Processing Studio */}
        <div className="lg:col-span-7 rounded-2xl bg-slate-950 text-white border border-slate-800 overflow-hidden shadow-xl flex flex-col">
          {/* Top Camera Toolbar */}
          <div className="px-4 py-3 bg-slate-900 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  cameraActive ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'
                }`}
              />
              <span className="text-xs font-semibold text-slate-200">
                {rawImageUrl
                  ? 'Document Enhancement Studio'
                  : cameraActive
                  ? 'Live Camera Preview'
                  : 'Camera Ready'}
              </span>
            </div>

            <div className="flex items-center gap-2">
              {!rawImageUrl && (
                <>
                  {!cameraActive ? (
                    <button
                      onClick={() => startCamera(facingMode)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-bold cursor-pointer"
                    >
                      <Camera className="h-3.5 w-3.5" /> Start Camera
                    </button>
                  ) : (
                    <>
                      <button
                        onClick={() => {
                          const next = facingMode === 'environment' ? 'user' : 'environment';
                          setFacingMode(next);
                          startCamera(next);
                        }}
                        className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200"
                        title="Switch Front/Rear Camera"
                      >
                        <SwitchCamera className="h-4 w-4" />
                      </button>
                      {torchSupported && (
                        <button
                          onClick={toggleTorch}
                          className={`p-1.5 rounded-lg ${
                            torchOn ? 'bg-amber-400 text-slate-950' : 'bg-slate-800 text-slate-200'
                          }`}
                          title="Toggle Flash/Torch"
                        >
                          <Flashlight className="h-4 w-4" />
                        </button>
                      )}
                      <button
                        onClick={stopCamera}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold"
                      >
                        <Square className="h-3 w-3" /> Stop
                      </button>
                    </>
                  )}
                </>
              )}
              {rawImageUrl && (
                <button
                  onClick={() => {
                    setRawImageUrl('');
                    setProcessedDataUrl('');
                    setUploadedRecord(null);
                    setPipelineStep(-1);
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Retake / New Scan
                </button>
              )}
            </div>
          </div>

          {/* Viewport */}
          <div className="relative flex-1 min-h-[380px] flex items-center justify-center bg-slate-950 overflow-hidden p-4">
            {!rawImageUrl ? (
              <>
                <video
                  ref={videoRef}
                  playsInline
                  muted
                  className={`w-full h-full max-h-[430px] object-cover rounded-xl ${
                    cameraActive ? 'block' : 'hidden'
                  }`}
                />

                {cameraActive && (
                  /* Document Boundary Guide + Scanning Laser + Focus Frame */
                  <div className="absolute inset-8 pointer-events-none border-2 border-teal-400/70 rounded-2xl shadow-[0_0_0_9999px_rgba(2,6,23,0.45)]">
                    <div className="absolute -top-1 -left-1 w-6 h-6 border-t-4 border-l-4 border-teal-400 rounded-tl-lg" />
                    <div className="absolute -top-1 -right-1 w-6 h-6 border-t-4 border-r-4 border-teal-400 rounded-tr-lg" />
                    <div className="absolute -bottom-1 -left-1 w-6 h-6 border-b-4 border-l-4 border-teal-400 rounded-bl-lg" />
                    <div className="absolute -bottom-1 -right-1 w-6 h-6 border-b-4 border-r-4 border-teal-400 rounded-br-lg" />
                    <div className="absolute left-3 right-3 h-0.5 bg-gradient-to-r from-transparent via-teal-400 to-transparent animate-scan-beam" />
                    <span className="absolute bottom-3 left-1/2 -translate-x-1/2 px-3 py-1 rounded-full bg-slate-900/80 text-[11px] font-medium text-teal-300">
                      Align {captureMode.replace('_', ' ')} inside frame
                    </span>
                  </div>
                )}

                {!cameraActive && (
                  <div className="text-center max-w-sm space-y-4">
                    <div className="h-16 w-16 rounded-2xl bg-slate-900 border border-slate-800 flex items-center justify-center mx-auto">
                      <ScanLine className="h-8 w-8 text-teal-400" />
                    </div>
                    <div>
                      <p className="font-display font-bold text-base text-white">
                        Ready to Scan Medical Document
                      </p>
                      <p className="text-xs text-slate-400 mt-1">
                        {cameraError ||
                          'Click "Start Camera" for live scanning, or upload an image file directly.'}
                      </p>
                    </div>
                    <div className="flex flex-wrap justify-center gap-3">
                      <button
                        onClick={() => startCamera(facingMode)}
                        className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-bold cursor-pointer"
                      >
                        <Camera className="h-4 w-4" /> Enable Camera
                      </button>
                      <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold cursor-pointer border border-slate-700">
                        <FileUp className="h-4 w-4 text-teal-400" /> Upload Photo Fallback
                        <input
                          type="file"
                          accept="image/*"
                          onChange={handleFallbackFile}
                          className="hidden"
                        />
                      </label>
                    </div>
                  </div>
                )}

                {cameraActive && (
                  <button
                    onClick={captureFromVideo}
                    className="absolute bottom-6 left-1/2 -translate-x-1/2 h-14 w-14 rounded-full bg-white border-4 border-teal-400 shadow-lg hover:scale-105 transition-transform flex items-center justify-center cursor-pointer"
                    title="Capture Document"
                  >
                    <div className="h-10 w-10 rounded-full bg-teal-500" />
                  </button>
                )}
              </>
            ) : (
              <div className="w-full flex flex-col items-center gap-3">
                <canvas
                  ref={previewCanvasRef}
                  className="max-h-[400px] max-w-full rounded-xl shadow-lg border border-slate-800 object-contain"
                />
              </div>
            )}
          </div>

          {/* Image Enhancement Controls */}
          {rawImageUrl && (
            <div className="p-4 bg-slate-900 border-t border-slate-800 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => setRotation((r) => (r + 90) % 360)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700"
                  >
                    <RotateCw className="h-3.5 w-3.5 text-teal-400" /> Rotate 90°
                  </button>
                  <button
                    onClick={() => setGrayscale((g) => !g)}
                    className={`px-2.5 py-1.5 rounded-lg border ${
                      grayscale
                        ? 'bg-teal-500 text-slate-950 border-teal-400 font-bold'
                        : 'bg-slate-800 border-slate-700'
                    }`}
                  >
                    Grayscale
                  </button>
                  <button
                    onClick={() => setSharpen((s) => !s)}
                    className={`px-2.5 py-1.5 rounded-lg border ${
                      sharpen
                        ? 'bg-teal-500 text-slate-950 border-teal-400 font-bold'
                        : 'bg-slate-800 border-slate-700'
                    }`}
                  >
                    Sharpen
                  </button>
                  <div className="inline-flex items-center gap-1 bg-slate-800 rounded-lg px-2 py-1">
                    <Crop className="h-3.5 w-3.5 text-teal-400" />
                    <select
                      value={cropPreset}
                      onChange={(e) => setCropPreset(e.target.value)}
                      className="bg-transparent text-xs focus:outline-none"
                    >
                      <option value="full" className="text-slate-900">Full Frame</option>
                      <option value="document" className="text-slate-900">Doc Trim (84%)</option>
                      <option value="center" className="text-slate-900">Center Crop (68%)</option>
                    </select>
                  </div>
                </div>

                <button
                  onClick={() => setShowBefore((b) => !b)}
                  className="px-2.5 py-1.5 rounded-lg bg-blue-600/20 text-blue-300 border border-blue-500/30 font-semibold"
                >
                  {showBefore ? 'Viewing: Original' : 'Compare Before/After'}
                </button>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <label className="flex items-center gap-2 text-slate-300">
                  <Sliders className="h-3.5 w-3.5 text-teal-400" />
                  <span>Brightness ({brightness}%)</span>
                  <input
                    type="range"
                    min="60"
                    max="160"
                    value={brightness}
                    onChange={(e) => setBrightness(Number(e.target.value))}
                    className="flex-1 accent-teal-400"
                  />
                </label>
                <label className="flex items-center gap-2 text-slate-300">
                  <span>Contrast ({contrast}%)</span>
                  <input
                    type="range"
                    min="70"
                    max="180"
                    value={contrast}
                    onChange={(e) => setContrast(Number(e.target.value))}
                    className="flex-1 accent-teal-400"
                  />
                </label>
              </div>
            </div>
          )}
        </div>

        {/* Right: Metadata, Progress Animation & OCR Verification */}
        <div className="lg:col-span-5 space-y-5">
          <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4">
            <h2 className="font-display font-bold text-base text-slate-900">
              1. Document Details & Processing
            </h2>

            <div className="space-y-3">
              <input
                placeholder="Document Title (e.g., Cardiology Prescription)"
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
              />
              <div className="grid grid-cols-2 gap-2.5">
                <input
                  placeholder="Hospital / Lab"
                  value={hospital}
                  onChange={(e) => setHospital(e.target.value)}
                  className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
                <input
                  type="date"
                  value={recordDate}
                  onChange={(e) => setRecordDate(e.target.value)}
                  className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
            </div>

            {/* Scanning Pipeline Progress */}
            {pipelineStep >= 0 && (
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 space-y-2">
                {PIPELINE_STEPS.map((label, idx) => {
                  const done = pipelineStep >= idx;
                  return (
                    <div key={label} className="flex items-center gap-2.5 text-xs">
                      <CheckCircle2
                        className={`h-4 w-4 ${
                          done ? 'text-teal-600' : 'text-slate-300'
                        }`}
                      />
                      <span className={done ? 'font-semibold text-slate-900' : 'text-slate-400'}>
                        {label}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}

            <button
              onClick={handleConfirmAndExtract}
              disabled={!processedDataUrl}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-teal-600 to-blue-700 hover:from-teal-700 hover:to-blue-800 disabled:opacity-40 text-white text-sm font-semibold shadow-sm flex items-center justify-center gap-2 cursor-pointer"
            >
              <UploadCloud className="h-4 w-4" />
              <span>Confirm Scan & Run OCR Extraction</span>
            </button>
          </div>

          {/* OCR Extraction Verification Panel */}
          {uploadedRecord && (
            <div className="rounded-2xl bg-white border border-teal-200 p-5 shadow-sm space-y-4 animate-fade-in">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4.5 w-4.5 text-teal-600" />
                  <h2 className="font-display font-bold text-base text-slate-900">
                    2. Verify Extracted Information
                  </h2>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 capitalize">
                    {uploadedRecord.processing_status?.replace('_', ' ')}
                  </span>
                  <span className="text-[11px] font-semibold text-slate-500">
                    Engine: {uploadedRecord.ocr_engine}
                  </span>
                </div>
              </div>

              {['needs_review', 'failed'].includes(uploadedRecord.processing_status) && (
                <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-900 flex items-center justify-between gap-3">
                  <span>
                    {uploadedRecord.error_message ||
                      uploadedRecord.status_message ||
                      'Document could not be read reliably.'}
                  </span>
                  <button
                    onClick={handleRetryScan}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold shrink-0 cursor-pointer"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Retry
                  </button>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Extracted OCR Text (Editable)
                </label>
                <textarea
                  rows={5}
                  value={editableText}
                  onChange={(e) => setEditableText(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 p-3 text-xs font-mono text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              {entities.length > 0 && (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-600">
                    Detected Medical Entities ({entities.length})
                  </p>
                  <div className="max-h-56 overflow-y-auto space-y-2">
                    {entities.map((ent, idx) => (
                      <div key={idx} className="rounded-xl border border-slate-200 p-2.5 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                            {ent.entity_type}
                          </span>
                          {ent.verified_by_user ? (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                              Verified
                            </span>
                          ) : (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                              AI-extracted, please verify
                            </span>
                          )}
                        </div>
                        <div className="grid grid-cols-12 gap-1.5 items-center text-xs">
                          <input
                            value={ent.entity_name}
                            onChange={(e) => {
                              const copy = [...entities];
                              copy[idx] = { ...copy[idx], entity_name: e.target.value };
                              setEntities(copy);
                            }}
                            className="col-span-5 rounded border border-slate-200 px-2 py-1"
                          />
                          <input
                            value={ent.entity_value}
                            onChange={(e) => {
                              const copy = [...entities];
                              copy[idx] = { ...copy[idx], entity_value: e.target.value };
                              setEntities(copy);
                            }}
                            className="col-span-4 rounded border border-slate-200 px-2 py-1"
                          />
                          <button
                            type="button"
                            onClick={() => {
                              const copy = [...entities];
                              copy[idx] = { ...copy[idx], verified_by_user: true };
                              setEntities(copy);
                            }}
                            className="col-span-1 p-1.5 rounded bg-emerald-50 hover:bg-emerald-100 text-emerald-700 flex justify-center cursor-pointer"
                            title="Confirm"
                          >
                            <Check className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setEntities(entities.filter((_, i) => i !== idx))}
                            className="col-span-2 p-1.5 rounded bg-rose-50 hover:bg-rose-100 text-rose-700 flex justify-center cursor-pointer"
                            title="Reject"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <button
                onClick={handleSaveVerification}
                disabled={savingVerified}
                className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold cursor-pointer"
              >
                {savingVerified ? 'Saving Verified Data...' : 'Save & Mark Verified'}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
