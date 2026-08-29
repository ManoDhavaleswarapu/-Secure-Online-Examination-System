// JavaScript for Secure Online Examination System

// 1. Face Registration & Verification Camera Controls
let webcamStream = null;
let captureInterval = null;
let proctorWarningsCount = 0;
const MAX_PROCTOR_WARNINGS = 4;
let showingInternalAlert = false;

// Helper to display warnings safely without causing a window blur feedback loop
function triggerAlert(message) {
    showingInternalAlert = true;
    alert(message);
    setTimeout(() => {
        showingInternalAlert = false;
    }, 200);
}

// Initialize Webcam Stream
function startWebcam(videoId, callback) {
    // Release any existing stream first
    stopWebcam();

    const video = document.getElementById(videoId);
    if (!video) return;

    navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } })
        .then(stream => {
            webcamStream = stream;
            video.srcObject = stream;
            const playPromise = video.play();
            if (playPromise !== undefined) {
                playPromise.catch(error => {
                    console.error("Webcam video play failed or was prevented:", error);
                });
            }
            if (callback) callback(true);
        })
        .catch(err => {
            console.error("Error accessing webcam: ", err);
            alert("Could not access webcam. Please ensure camera permissions are granted.");
            if (callback) callback(false);
        });
}

// Stop Webcam Stream
function stopWebcam() {
    if (webcamStream) {
        webcamStream.getTracks().forEach(track => track.stop());
        webcamStream = null;
    }
    // Clear srcObject on all video elements to fully release device camera
    document.querySelectorAll('video').forEach(video => {
        if (video.srcObject) {
            video.srcObject = null;
        }
    });
    if (captureInterval) {
        clearInterval(captureInterval);
        clearTimeout(captureInterval);
        captureInterval = null;
    }
}

// Capture frame from video and convert to base64
function captureFrame(videoId, canvasId) {
    const video = document.getElementById(videoId);
    const canvas = document.getElementById(canvasId);
    if (!video || !canvas) return null;

    const context = canvas.getContext('2d');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.8);
}

// 2. Face Registration Handler
function initFaceRegistration(videoId, canvasId, captureBtnId, formId, imgInputId) {
    startWebcam(videoId, (success) => {
        if (!success) return;
        
        const captureBtn = document.getElementById(captureBtnId);
        const form = document.getElementById(formId);
        const imgInput = document.getElementById(imgInputId);
        
        if (captureBtn) {
            captureBtn.onclick = () => {
                const dataUrl = captureFrame(videoId, canvasId);
                if (dataUrl) {
                    imgInput.value = dataUrl;
                    stopWebcam();
                    form.submit();
                } else {
                    alert("Failed to capture image. Please try again.");
                }
            };
        }
    });
}

// 3. Face Verification Handler (Before Exam Starts)
let currentVerificationExamId = null;

function initFaceVerification(videoId, canvasId, verifyBtnId, examId) {
    if (currentVerificationExamId === examId) {
        console.log("Face verification already initialized for exam:", examId);
        return;
    }
    currentVerificationExamId = examId;

    startWebcam(videoId, (success) => {
        if (!success) {
            currentVerificationExamId = null;
            return;
        }

        const verifyBtn = document.getElementById(verifyBtnId);
        if (verifyBtn) {
            verifyBtn.onclick = () => {
                verifyBtn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Verifying...';
                verifyBtn.disabled = true;

                const dataUrl = captureFrame(videoId, canvasId);
                if (!dataUrl) {
                    alert("Could not capture image. Verify webcam is working.");
                    verifyBtn.innerHTML = "Verify Face";
                    verifyBtn.disabled = false;
                    return;
                }

                fetch('/face_verify', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        image: dataUrl,
                        exam_id: examId
                    })
                })
                .then(res => res.json())
                .then(data => {
                    if (data.status === 'success') {
                        stopWebcam();
                        alert("Face Verified Successfully! Redirecting to the exam...");
                        window.location.href = `/exam/${examId}`;
                    } else {
                        alert("Face verification failed. Please align your face and try again. Details: " + data.message);
                        verifyBtn.innerHTML = "Verify Face";
                        verifyBtn.disabled = false;
                    }
                })
                .catch(err => {
                    console.error("Verification error:", err);
                    alert("Verification failed due to a server error. Please try again.");
                    verifyBtn.innerHTML = "Verify Face";
                    verifyBtn.disabled = false;
                });
            };
        }
    });
}

// Document-level listeners for the single verifyFaceModal
document.addEventListener('show.bs.modal', (e) => {
    if (e.target.id === 'verifyFaceModal') {
        const button = e.relatedTarget;
        if (button) {
            const examId = button.getAttribute('data-exam-id');
            const examTitle = button.getAttribute('data-exam-title');
            
            const titleElem = document.getElementById('modal-exam-title');
            if (titleElem) titleElem.textContent = examTitle;
            
            const verifyBtn = document.getElementById('verify-btn');
            if (verifyBtn) verifyBtn.setAttribute('data-exam-id', examId);
        }
    }
});

document.addEventListener('shown.bs.modal', (e) => {
    if (e.target.id === 'verifyFaceModal') {
        const verifyBtn = document.getElementById('verify-btn');
        if (verifyBtn) {
            const examId = verifyBtn.getAttribute('data-exam-id');
            initFaceVerification('verify-webcam', 'verify-canvas', 'verify-btn', examId);
        }
    }
});

document.addEventListener('hidden.bs.modal', (e) => {
    stopWebcam();
    if (e.target.id === 'verifyFaceModal') {
        currentVerificationExamId = null;
        console.log("Face verification state reset.");
        
        // Reset verify button HTML just in case
        const verifyBtn = document.getElementById('verify-btn');
        if (verifyBtn) {
            verifyBtn.innerHTML = "Verify Face";
            verifyBtn.disabled = false;
        }
    }
});

// 4. Browser Lockdown and Live Proctoring (Exam Screen)
function initExamLockdown(videoId, canvasId, examId, cameraRequired) {
    if (cameraRequired) {
        // A. Start Webcam and Setup AI Proctoring
        startWebcam(videoId, (success) => {
            if (!success) {
                console.warn("Continuing exam without webcam proctoring (camera disabled).");
                return;
            }

            // Use recursive setTimeout instead of setInterval to prevent concurrent request piling
            function sendProctorFrame() {
                const dataUrl = captureFrame(videoId, canvasId);
                if (!dataUrl) {
                    captureInterval = setTimeout(sendProctorFrame, 3000);
                    return;
                }

                fetch(`/detect_cheating/${examId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ image: dataUrl })
                })
                .then(res => res.json())
                .then(data => {
                    const statusDiv = document.getElementById('proctoring-status');
                    if (statusDiv) {
                        if (data.cheating_detected) {
                            // If phone is detected, submit exam instantly!
                            if (data.phone_detected) {
                                triggerAlert("CRITICAL VIOLATION: A mobile phone was detected in the camera feed! Your exam is being submitted immediately.");
                                autoSubmitExam();
                                return;
                            }
                            
                            // Check if it is a "No face visible" warning
                            if (data.message && data.message.toLowerCase().includes("no face")) {
                                // Show screen warning but do not increment warnings or block
                                statusDiv.innerText = "Notice: Face not visible. Please get closer to the camera.";
                                statusDiv.style.display = 'block';
                            } else {
                                statusDiv.innerText = `Warning: ${data.message}`;
                                statusDiv.style.display = 'block';
                                
                                proctorWarningsCount++;
                                if (proctorWarningsCount >= MAX_PROCTOR_WARNINGS) {
                                    triggerAlert(`Security violation: ${data.message}\n\nYou have violated proctor rules 4 times. Your exam will now be submitted automatically.`);
                                    autoSubmitExam();
                                    return;
                                } else {
                                    triggerAlert(`Warning ${proctorWarningsCount}/${MAX_PROCTOR_WARNINGS}: ${data.message}`);
                                }
                            }
                        } else {
                            statusDiv.style.display = 'none';
                        }
                    }
                    captureInterval = setTimeout(sendProctorFrame, 3000);
                })
                .catch(err => {
                    console.error("Proctoring API error:", err);
                    captureInterval = setTimeout(sendProctorFrame, 3000);
                });
            }

            captureInterval = setTimeout(sendProctorFrame, 3000);
        });
    } else {
        console.log("Camera proctoring is disabled for this exam.");
    }

    // B. Disable Right Click (Context Menu)
    document.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        triggerAlert("Right-click is disabled during the exam.");
        logLockdownEvent(examId, "Right-click attempted");
    });

    // C. Disable Copy/Paste
    document.addEventListener('copy', (e) => {
        e.preventDefault();
        triggerAlert("Copying text is disabled during the exam.");
        logLockdownEvent(examId, "Copy attempted");
    });

    document.addEventListener('paste', (e) => {
        e.preventDefault();
        triggerAlert("Pasting text is disabled during the exam.");
        logLockdownEvent(examId, "Paste attempted");
    });

    // D. Disable Text Selection
    document.addEventListener('selectstart', (e) => {
        e.preventDefault();
    });

    // E. Prevent Common Shortcuts (Ctrl+C, Ctrl+V, F12, Ctrl+U, Ctrl+Shift+I, etc.)
    document.addEventListener('keydown', (e) => {
        let isCheating = false;
        
        // F12 key
        if (e.key === 'F12' || e.keyCode === 123) {
            isCheating = true;
        }
        // Ctrl + Shift + I (DevTools)
        if (e.ctrlKey && e.shiftKey && (e.key === 'I' || e.key === 'i' || e.keyCode === 73)) {
            isCheating = true;
        }
        // Ctrl + U (View Source)
        if (e.ctrlKey && (e.key === 'U' || e.key === 'u' || e.keyCode === 85)) {
            isCheating = true;
        }
        // Ctrl + C / Ctrl + V
        if (e.ctrlKey && (e.key === 'C' || e.key === 'c' || e.key === 'V' || e.key === 'v')) {
            isCheating = true;
        }

        if (isCheating) {
            e.preventDefault();
            triggerAlert("This shortcut is disabled during the exam.");
            logLockdownEvent(examId, `Key shortcut blocked: ${e.key || e.keyCode}`);
        }
    });

    // F. Warn when user loses focus (tabs away)
    window.addEventListener('blur', () => {
        if (showingInternalAlert) return;
        proctorWarningsCount++;
        logLockdownEvent(examId, `User lost window focus (tabbed away) (Warning: ${proctorWarningsCount}/${MAX_PROCTOR_WARNINGS})`);
        
        if (proctorWarningsCount >= MAX_PROCTOR_WARNINGS) {
            triggerAlert("Warning: You switch tabs or left the screen too many times. Your exam will now be submitted automatically.");
            autoSubmitExam();
        } else {
            triggerAlert(`Warning ${proctorWarningsCount}/${MAX_PROCTOR_WARNINGS}: Do not switch tabs or leave the exam screen!`);
        }
    });

    // G. Fullscreen API Enforcement
    const startFullscreenBtn = document.getElementById('start-fullscreen-btn');
    const examInterface = document.getElementById('exam-interface');
    const instructionSection = document.getElementById('instructions-section');

    if (startFullscreenBtn && examInterface && instructionSection) {
        startFullscreenBtn.onclick = () => {
            enterFullscreen(examInterface)
                .then(() => {
                    instructionSection.style.display = 'none';
                    examInterface.classList.remove('d-none');
                    logLockdownEvent(examId, "Fullscreen mode entered, exam started");
                })
                .catch(err => {
                    console.error("Fullscreen error:", err);
                    alert("Fullscreen is required to take this exam. Please try again.");
                });
        };
    }

    // Monitor Fullscreen Change Events
    document.addEventListener('fullscreenchange', handleFullscreenChange);
    document.addEventListener('webkitfullscreenchange', handleFullscreenChange);
    document.addEventListener('mozfullscreenchange', handleFullscreenChange);
    document.addEventListener('MSFullscreenChange', handleFullscreenChange);

    function handleFullscreenChange() {
        const isFullscreen = document.fullscreenElement || 
                             document.webkitFullscreenElement || 
                             document.mozFullScreenElement || 
                             document.msFullscreenElement;

        // If instructions are hidden, it means the exam is active and fullscreen should be maintained
        if (instructionSection && instructionSection.style.display === 'none') {
            if (!isFullscreen) {
                proctorWarningsCount++;
                logLockdownEvent(examId, `Exited fullscreen (Warning: ${proctorWarningsCount}/${MAX_PROCTOR_WARNINGS})`);
                
                if (proctorWarningsCount >= MAX_PROCTOR_WARNINGS) {
                    triggerAlert("You have violated fullscreen restrictions too many times. Your exam will now be submitted automatically.");
                    autoSubmitExam();
                } else {
                    triggerAlert(`WARNING: Fullscreen is required! You exited fullscreen. Warning ${proctorWarningsCount}/${MAX_PROCTOR_WARNINGS}. Re-enter fullscreen immediately!`);
                    
                    // Show custom banner to force re-entering fullscreen
                    const reEnterBtn = document.getElementById('re-enter-fullscreen-btn');
                    if (reEnterBtn) {
                        reEnterBtn.style.display = 'block';
                    }
                }
            } else {
                const reEnterBtn = document.getElementById('re-enter-fullscreen-btn');
                if (reEnterBtn) {
                    reEnterBtn.style.display = 'none';
                }
            }
        }
    }

    // Connect re-enter fullscreen button
    const reEnterBtn = document.getElementById('re-enter-fullscreen-btn');
    if (reEnterBtn) {
        reEnterBtn.onclick = () => {
            enterFullscreen(examInterface);
        };
    }
}

// Enter Fullscreen helper
function enterFullscreen(element) {
    if (element.requestFullscreen) return element.requestFullscreen();
    if (element.mozRequestFullScreen) return element.mozRequestFullScreen();
    if (element.webkitRequestFullscreen) return element.webkitRequestFullscreen();
    if (element.msRequestFullscreen) return element.msRequestFullscreen();
    return Promise.reject("Fullscreen API not supported");
}

// Log browser lockdown violation to server
function logLockdownEvent(examId, eventMessage) {
    console.warn("Logging security event:", eventMessage);
    fetch(`/log_cheating/${examId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event: eventMessage })
    }).catch(err => console.error("Error logging cheating event:", err));
}

// Auto-submit exam
function autoSubmitExam() {
    stopWebcam();
    const examForm = document.getElementById('exam-submit-form');
    if (examForm) {
        examForm.submit();
    }
}
