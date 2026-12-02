/**
 * script.js - Client-side interactivity & validation for Ride On Rentals
 */

document.addEventListener("DOMContentLoaded", () => {
    initMobileNav();
    initRevealAnimations();
    initAlertDismiss();
    initAuthValidation();
    initBookingCalculator();
    initAdminTabs();
    initVehicleDetailMap();
    initChatbot();
});

/* 1. Responsive Mobile Navigation Toggle */
function initMobileNav() {
    const toggleBtn = document.getElementById("navToggle");
    const navMenu = document.getElementById("navMenu");
    if (!toggleBtn || !navMenu) return;

    toggleBtn.addEventListener("click", () => {
        navMenu.classList.toggle("open");
        const isOpen = navMenu.classList.contains("open");
        toggleBtn.setAttribute("aria-expanded", String(isOpen));
    });
}

/* 2. Scroll Reveal Animations */
function initRevealAnimations() {
    const elements = document.querySelectorAll(".reveal");
    if (!elements.length) return;

    if (!("IntersectionObserver" in window)) {
        elements.forEach((el) => el.classList.add("visible"));
        return;
    }

    const observer = new IntersectionObserver(
        (entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("visible");
                    observer.unobserve(entry.target);
                }
            });
        },
        { threshold: 0.1 }
    );

    elements.forEach((el) => observer.observe(el));
}

/* 3. Dismiss Flash Alerts */
function initAlertDismiss() {
    document.querySelectorAll(".alert-close").forEach((btn) => {
        btn.addEventListener("click", () => {
            const alertBox = btn.closest(".alert");
            if (alertBox) alertBox.remove();
        });
    });
}

/* 4. Form Validation for Register & Login */
function initAuthValidation() {
    const registerForm = document.getElementById("registerForm");
    if (registerForm) {
        registerForm.addEventListener("submit", (event) => {
            let valid = true;
            const fullName = registerForm.querySelector("#full_name");
            const email = registerForm.querySelector("#email");
            const phone = registerForm.querySelector("#phone");
            const password = registerForm.querySelector("#password");
            const confirmPassword = registerForm.querySelector("#confirm_password");

            clearErrors(registerForm);

            if (!fullName.value.trim() || fullName.value.trim().length < 2) {
                showFieldError("full_name_error", "Please enter your full name (at least 2 characters).");
                valid = false;
            }

            if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim())) {
                showFieldError("email_error", "Please enter a valid email address.");
                valid = false;
            }

            if (!/^[0-9+\-\s()]{7,20}$/.test(phone.value.trim())) {
                showFieldError("phone_error", "Please enter a valid phone number.");
                valid = false;
            }

            if (password.value.length < 6) {
                showFieldError("password_error", "Password must be at least 6 characters long.");
                valid = false;
            }

            if (password.value !== confirmPassword.value) {
                showFieldError("confirm_password_error", "Passwords do not match.");
                valid = false;
            }

            if (!valid) {
                event.preventDefault();
            }
        });
    }

    const contactForm = document.getElementById("contactForm");
    if (contactForm) {
        contactForm.addEventListener("submit", (event) => {
            clearErrors(contactForm);
            let valid = true;

            const name = contactForm.querySelector("#name");
            const email = contactForm.querySelector("#email");
            const subject = contactForm.querySelector("#subject");
            const message = contactForm.querySelector("#message");

            if (!name.value.trim()) {
                showFieldError("contact_name_error", "Please enter your name.");
                valid = false;
            }
            if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim())) {
                showFieldError("contact_email_error", "Please enter a valid email address.");
                valid = false;
            }
            if (!subject.value.trim()) {
                showFieldError("contact_subject_error", "Please enter a subject.");
                valid = false;
            }
            if (message.value.trim().length < 10) {
                showFieldError("contact_message_error", "Message must be at least 10 characters.");
                valid = false;
            }

            if (!valid) {
                event.preventDefault();
            }
        });
    }
}

function showFieldError(elementId, message) {
    const el = document.getElementById(elementId);
    if (el) el.textContent = message;
}

function clearErrors(form) {
    form.querySelectorAll(".field-error").forEach((el) => {
        el.textContent = "";
    });
}

/* 5. Automatic Rental Cost Calculator on Booking Page */
function initBookingCalculator() {
    const bookingForm = document.getElementById("bookingForm");
    // booking.html includes its own GST + service fee calculator when #summaryGST is present
    if (!bookingForm || document.getElementById("summaryGST")) return;

    const pickupInput = document.getElementById("pickup_date");
    const returnInput = document.getElementById("return_date");
    const dailyRateEl = document.getElementById("dailyRateValue");
    const daysEl = document.getElementById("summaryDays");
    const totalEl = document.getElementById("summaryTotal");
    const dateErrorEl = document.getElementById("booking_date_error");

    const dailyRate = parseFloat(dailyRateEl?.dataset.rate || "0");
    const todayStr = new Date().toISOString().split("T")[0];

    if (pickupInput && !pickupInput.min) {
        pickupInput.min = todayStr;
    }

    function updatePriceSummary() {
        if (dateErrorEl) dateErrorEl.textContent = "";

        const pickupVal = pickupInput.value;
        const returnVal = returnInput.value;

        if (pickupVal) {
            returnInput.min = pickupVal;
        }

        if (!pickupVal || !returnVal) {
            daysEl.textContent = "0 days";
            totalEl.textContent = "₹0";
            return;
        }

        const startDate = new Date(pickupVal + "T00:00:00");
        const endDate = new Date(returnVal + "T00:00:00");

        if (endDate < startDate) {
            if (dateErrorEl) {
                dateErrorEl.textContent = "Return date must be on or after the pickup date.";
            }
            daysEl.textContent = "0 days";
            totalEl.textContent = "₹0";
            return;
        }

        // Inclusive day count: same-day pickup and return counts as 1 day
        const diffMs = endDate - startDate;
        const totalDays = Math.floor(diffMs / (1000 * 60 * 60 * 24)) + 1;
        const totalCost = totalDays * dailyRate;

        daysEl.textContent = totalDays === 1 ? "1 day" : `${totalDays} days`;
        totalEl.textContent = `₹${Math.round(totalCost).toLocaleString('en-IN')}`;
    }

    pickupInput.addEventListener("change", updatePriceSummary);
    returnInput.addEventListener("change", updatePriceSummary);
    updatePriceSummary();

    bookingForm.addEventListener("submit", (event) => {
        updatePriceSummary();
        const startDate = new Date(pickupInput.value + "T00:00:00");
        const endDate = new Date(returnInput.value + "T00:00:00");
        if (!pickupInput.value || !returnInput.value || endDate < startDate) {
            event.preventDefault();
            if (dateErrorEl) {
                dateErrorEl.textContent = "Please choose valid pickup and return dates.";
            }
        }
    });
}

/* 6. Admin Dashboard Tabs & Edit Modal Helper */
function initAdminTabs() {
    const tabButtons = document.querySelectorAll(".tab-btn");
    const tabPanels = document.querySelectorAll(".tab-panel");
    if (!tabButtons.length) return;

    tabButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            const target = btn.dataset.tab;
            tabButtons.forEach((b) => b.classList.remove("active"));
            tabPanels.forEach((p) => p.classList.remove("active"));
            btn.classList.add("active");
            const activePanel = document.getElementById(target);
            if (activePanel) activePanel.classList.add("active");
        });
    });
}

function populateEditVehicle(vehicle) {
    const form = document.getElementById("vehicleForm");
    if (!form) return;

    document.getElementById("vehicleFormTitle").textContent = `Edit Vehicle: ${vehicle.name}`;
    document.getElementById("vehicleSubmitBtn").textContent = "Update Vehicle";
    document.getElementById("cancelEditBtn").style.display = "inline-flex";

    form.action = `/admin/vehicles/edit/${vehicle.id}`;
    form.querySelector("#v_name").value = vehicle.name;
    form.querySelector("#v_brand").value = vehicle.brand;
    form.querySelector("#v_model").value = vehicle.model;
    form.querySelector("#v_type").value = vehicle.vehicle_type;
    form.querySelector("#v_category").value = vehicle.category;
    form.querySelector("#v_price").value = vehicle.price_per_day;
    form.querySelector("#v_fuel").value = vehicle.fuel_type;
    form.querySelector("#v_transmission").value = vehicle.transmission;
    form.querySelector("#v_seats").value = vehicle.seats;
    form.querySelector("#v_mileage").value = vehicle.mileage;
    form.querySelector("#v_year").value = vehicle.year;
    form.querySelector("#v_reg").value = vehicle.registration_number;
    form.querySelector("#v_image").value = vehicle.image_url;
    form.querySelector("#v_status").value = vehicle.availability_status;
    form.querySelector("#v_description").value = vehicle.description;
    form.querySelector("#v_featured").checked = Boolean(vehicle.featured);

    // Hub & GPS fields
    const hubCityEl = form.querySelector("#v_hub_city");
    if (hubCityEl) hubCityEl.value = vehicle.hub_city || "Bengaluru";
    const hubAddrEl = form.querySelector("#v_hub_address");
    if (hubAddrEl) hubAddrEl.value = vehicle.hub_address || "";
    const latEl = form.querySelector("#v_latitude");
    if (latEl) latEl.value = vehicle.latitude || "";
    const lngEl = form.querySelector("#v_longitude");
    if (lngEl) lngEl.value = vehicle.longitude || "";

    form.scrollIntoView({ behavior: "smooth", block: "start" });
}

function resetVehicleForm() {
    const form = document.getElementById("vehicleForm");
    if (!form) return;
    form.reset();
    form.action = "/admin/vehicles/add";
    document.getElementById("vehicleFormTitle").textContent = "Add New Vehicle";
    document.getElementById("vehicleSubmitBtn").textContent = "Add Vehicle";
    document.getElementById("cancelEditBtn").style.display = "none";
}

/* 7. Vehicle Details Hub Leaflet Map */
function initVehicleDetailMap() {
    const mapEl = document.getElementById("vehicleDetailMap");
    if (!mapEl || typeof L === "undefined") return;

    const lat = parseFloat(mapEl.dataset.lat);
    const lng = parseFloat(mapEl.dataset.lng);
    if (Number.isNaN(lat) || Number.isNaN(lng)) return;

    const name = mapEl.dataset.name || "Vehicle Location";
    const hub = mapEl.dataset.hub || "";

    const detailMap = L.map(mapEl).setView([lat, lng], 13);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 18,
    }).addTo(detailMap);

    const marker = L.marker([lat, lng]).addTo(detailMap);
    const popupHtml = hub ? `<strong>${escapeHtml(name)}</strong><br>${escapeHtml(hub)}` : `<strong>${escapeHtml(name)}</strong>`;
    marker.bindPopup(popupHtml).openPopup();
}

/* 8. Floating AI Ride Concierge Chatbot */
function initChatbot() {
    const root = document.getElementById("rorChatbot");
    const toggleBtn = document.getElementById("chatbotToggle");
    const chatWindow = document.getElementById("chatbotWindow");
    const closeBtn = document.getElementById("chatbotClose");
    const resetBtn = document.getElementById("chatbotReset");
    const form = document.getElementById("chatbotForm");
    const input = document.getElementById("chatbotInput");
    const sendBtn = document.getElementById("chatbotSendBtn");
    const messagesEl = document.getElementById("chatbotMessages");
    const chips = document.querySelectorAll(".chat-chip");

    if (!root || !toggleBtn || !chatWindow || !form || !input || !messagesEl) return;

    function setOpen(isOpen) {
        chatWindow.classList.toggle("open", isOpen);
        chatWindow.setAttribute("aria-hidden", String(!isOpen));
        if (isOpen) {
            setTimeout(() => input.focus(), 50);
        }
    }

    function appendMessage(role, text) {
        const msg = document.createElement("div");
        msg.className = `chat-msg ${role}`;
        msg.textContent = text;
        messagesEl.appendChild(msg);
        messagesEl.scrollTop = messagesEl.scrollHeight;
        return msg;
    }

    async function sendMessage(text) {
        const trimmed = text.trim();
        if (!trimmed) return;

        appendMessage("user", trimmed);
        input.value = "";
        input.disabled = true;
        if (sendBtn) sendBtn.disabled = true;

        const loadingEl = appendMessage("bot loading", "Thinking...");

        try {
            const response = await fetch("/api/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: trimmed }),
            });
            const data = await response.json();
            loadingEl.remove();

            if (response.ok && data.ok) {
                appendMessage("bot", data.reply);
            } else {
                appendMessage("bot error", data.error || "Unable to reach RideAI right now.");
            }
        } catch (_err) {
            loadingEl.remove();
            appendMessage("bot error", "Network error while contacting RideAI.");
        } finally {
            input.disabled = false;
            if (sendBtn) sendBtn.disabled = false;
            input.focus();
        }
    }

    toggleBtn.addEventListener("click", () => {
        setOpen(!chatWindow.classList.contains("open"));
    });

    if (closeBtn) {
        closeBtn.addEventListener("click", () => setOpen(false));
    }

    if (resetBtn) {
        resetBtn.addEventListener("click", async () => {
            try {
                await fetch("/api/chat/reset", { method: "POST" });
            } catch (_err) {
                // Ignore network errors on reset
            }
            messagesEl.innerHTML = "";
            appendMessage(
                "bot",
                "Namaste! Ask me about available cars or bikes across India, INR + 18% GST rental estimates, booking rules, or your booking status."
            );
        });
    }

    chips.forEach((chip) => {
        chip.addEventListener("click", () => {
            const prompt = chip.dataset.prompt || chip.textContent || "";
            setOpen(true);
            sendMessage(prompt);
        });
    });

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        sendMessage(input.value);
    });
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text);
    return div.innerHTML;
}
