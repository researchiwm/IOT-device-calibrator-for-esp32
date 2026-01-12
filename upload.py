import sys
import os
import json
import serial
import serial.tools.list_ports
import threading
import time
import pytz
from datetime import datetime
from tzlocal import get_localzone
from PyQt5 import QtWidgets, QtCore, QtGui
from PyQt5.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget, QProgressBar, QGraphicsDropShadowEffect
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QColor 

CONFIG_FILE = "scale_config.json"

default_config = {
    "WPA_Encryption": "yes",
    "ssid": "",
    "EAP_PASSWORD": "",
    "EAP_ANONYMOUS_IDENTITY": "",
    "EAP_IDENTITY": "",
    "EAP_USERNAME": "",
    "UID": "",
    "Email_Address": "",
    "Calibration": "",
    "Timezone": "UTC"
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return default_config
    return default_config

def save_config(values):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(values, f, indent=2)
        QtWidgets.QMessageBox.information(None, "Saved", "Settings saved successfully.")
    except Exception as e:
        QtWidgets.QMessageBox.critical(None, "Error", f"Failed to save config:\n{e}")

def serial_ports():
    ports = serial.tools.list_ports.comports()
    valid_ports = []
    for p in ports:
        desc = p.description.lower()
        hwid = p.hwid.lower()
        if any(x in desc for x in ["bluetooth", "modem", "virtual"]) or "bthenum" in hwid:
            continue
        valid_ports.append(p.device)
    return valid_ports

class ScaleConfigurator(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("⚖️ Scale Config Tool")
        self.resize(1100, 700)
        self.failed_ports = set()
        self.ser = None
        self.COM_PORT = None
        self.reading_active = True
        self.config = load_config()

        self.fields = {
            "WPA_Encryption": "Enterprise Wifi (yes/no)",
            "ssid": "Wi-fi Name (e.g. eduroam/home wifi)",
            "EAP_PASSWORD": "Wi-Fi Password",
            "EAP_ANONYMOUS_IDENTITY": "Anonymous Identity",
            "EAP_IDENTITY": "EAP Identity",
            "EAP_USERNAME": "Username",
            "UID": "Unique Scale ID",
            "Email_Address": "User Email"
        }
        self.entries = {}

        self.setStyleSheet(self.load_stylesheet())
        self.initUI()

        self.auto_refresh_timer = QtCore.QTimer()
        self.auto_refresh_timer.timeout.connect(self.auto_refresh_ports)
        self.auto_refresh_timer.start(2000)

        threading.Thread(target=self.detect_port, daemon=True).start()

    def initUI(self):
        outer_layout = QtWidgets.QHBoxLayout()
        left_layout = QtWidgets.QVBoxLayout()

        title = QtWidgets.QLabel("⚙️ Configure IWM Smart Scale")
        title.setObjectName("MainTitle")
        title.setAlignment(QtCore.Qt.AlignCenter)
        left_layout.addSpacing(10)
        left_layout.addWidget(title)
        left_layout.addSpacing(10)

        form_group = QtWidgets.QGroupBox("🔧 Scale Wi-Fi Settings")
        form_layout = QtWidgets.QFormLayout()
        form_layout.setVerticalSpacing(12)
        for key, label in self.fields.items():
            if key == "WPA_Encryption":
                entry = QtWidgets.QComboBox()
                entry.addItems(["yes", "no"])
                entry.setCurrentText(self.config.get(key, "yes"))
            else:
                entry = QtWidgets.QLineEdit(self.config.get(key, ""))
                entry.setPlaceholderText(label)
                entry.setToolTip(f"Enter {label.lower()}")
            entry.setMinimumHeight(36)
            self.entries[key] = entry
            form_layout.addRow(f"{label}:", entry)
        form_group.setLayout(form_layout)
        left_layout.addWidget(form_group)
        left_layout.addSpacing(20)

        button_row = QtWidgets.QHBoxLayout()
        save_upload_btn = QtWidgets.QPushButton("📏 Save && Upload Settings")
        save_upload_btn.clicked.connect(self.save_and_upload)
        confirm_btn = QtWidgets.QPushButton("✅ Confirm Transfer")
        confirm_btn.clicked.connect(self.send_data1)
        button_row.addWidget(save_upload_btn)
        button_row.addWidget(confirm_btn)
        left_layout.addLayout(button_row)
        left_layout.addSpacing(20)

        cal_group = QtWidgets.QGroupBox("🕒 Calibration & Time")
        cal_layout = QtWidgets.QFormLayout()

        cal_row = QtWidgets.QHBoxLayout()
        self.cal_input = QtWidgets.QLineEdit(self.config.get("Calibration", ""))
        self.cal_input.setPlaceholderText("Enter calibration factor (numeric)")
        cal_update_btn = QtWidgets.QPushButton("Update Calibration")
        cal_update_btn.clicked.connect(self.send_calibration_only)
        cal_row.addWidget(self.cal_input)
        cal_row.addWidget(cal_update_btn)
        cal_layout.addRow("Calibration Factor:", cal_row)

        # --- Auto-detect timezone ---
        local_tz = get_localzone()
        local_tz_name = local_tz.key if hasattr(local_tz, 'key') else str(local_tz)
        local_tz = pytz.timezone(local_tz_name)
        localized_dt = local_tz.localize(datetime.now(), is_dst=None)
        offset_sec = localized_dt.utcoffset().total_seconds()
        gmt_offset = int(offset_sec // 3600)
        offset_str = f"UTC{gmt_offset:+}"

        tz_row = QtWidgets.QHBoxLayout()
        self.timezone_combo = QtWidgets.QComboBox()
        self.timezone_combo.addItems(pytz.all_timezones)
        self.timezone_combo.setCurrentText(self.config.get("Timezone", local_tz_name))
        tz_update_btn = QtWidgets.QPushButton("Update Time")
        tz_update_btn.clicked.connect(self.send_timezone_only)
        tz_row.addWidget(self.timezone_combo)
        tz_row.addWidget(tz_update_btn)

        self.tz_info_label = QtWidgets.QLabel(f"🕒 Detected: {local_tz_name} ({offset_str})")
        self.tz_info_label.setStyleSheet("color: gray; font-size: 20px;")

        cal_layout.addRow("Select Timezone:", tz_row)
        cal_layout.addRow("Detected Timezone:", self.tz_info_label)

        cal_group.setLayout(cal_layout)
        left_layout.addWidget(cal_group)
        left_layout.addSpacing(20)

        right_layout = QtWidgets.QVBoxLayout()
        self.status_label = QtWidgets.QLabel("🔍 Scanning ports...")
        self.status_label.setAlignment(QtCore.Qt.AlignCenter)
        right_layout.addWidget(self.status_label)

        refresh_row = QtWidgets.QHBoxLayout()
        self.refresh_button = QtWidgets.QPushButton("🔁 Refresh Port")
        self.refresh_button.clicked.connect(self.auto_refresh_ports)
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.hide()
        refresh_row.addWidget(self.refresh_button)
        refresh_row.addWidget(self.progress_bar)
        right_layout.addLayout(refresh_row)

        log_group = QtWidgets.QGroupBox("📱 Live Sensor Output")
        log_layout = QtWidgets.QVBoxLayout()
        self.output_text = QtWidgets.QPlainTextEdit()
        self.output_text.setReadOnly(True)
        self.output_text.setMaximumBlockCount(1000)
        self.output_text.setFont(QtGui.QFont("Consolas", 12))
        log_layout.addWidget(self.output_text)
        log_group.setLayout(log_layout)
        right_layout.addWidget(log_group)

        control_row = QtWidgets.QHBoxLayout()
        self.stop_button = QtWidgets.QPushButton("⏸️ Stop Output")
        self.stop_button.clicked.connect(self.stop_reading)
        self.restart_button = QtWidgets.QPushButton("▶️ Restart Output")
        self.restart_button.clicked.connect(self.restart_reading)
        clear_btn = QtWidgets.QPushButton("🧹 Clear Output")
        clear_btn.clicked.connect(lambda: self.output_text.clear())
        control_row.addWidget(self.stop_button)
        control_row.addWidget(self.restart_button)
        control_row.addWidget(clear_btn)
        right_layout.addLayout(control_row)

        outer_layout.addLayout(left_layout, 2)
        outer_layout.addLayout(right_layout, 3)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        container = QtWidgets.QWidget()
        container.setLayout(outer_layout)
        scroll.setWidget(container)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(scroll)
        self.setLayout(layout)

        self.sensor_thread = threading.Thread(target=self.read_sensor_loop, daemon=True)
        self.sensor_thread.start()

    def AssignSerialPort(self, test_string="Welcome to IWM", baudrate=115200, timeout=1):
        ports = serial_ports()
        print(f"[Scan] Found ports: {ports}")

        for port in ports:
            print(f"[Scan] Trying port: {port}")
            if port in self.failed_ports:
                print(f"[Skip] {port} skipped (previous failure)")
                continue
            try:
                with serial.Serial(port, baudrate=baudrate, timeout=timeout) as ser:
                    ser.reset_input_buffer()
                    ser.reset_output_buffer()
                    ser.write((test_string + "\r\n").encode())
                    time.sleep(1.5)  # Slightly increased for slow devices
                    response = ""
                    for _ in range(3):  # Read multiple lines if needed
                        line = ser.readline().decode("utf-8", errors="ignore").strip()
                        print(f"[Line] {line}")
                        response += line

                    print(f"[Response] Combined from {port}: '{response}'")
                    if test_string in response:
                        print(f"[✅ Match] Found transceiver on {port}")
                        return port
                    else:
                        print(f"[❌ No Match] '{test_string}' not in '{response}'")
            except Exception as e:
                print(f"[Error] Could not open {port}: {e}")

            self.failed_ports.add(port)

        print("[Result] No valid transceiver found.")
        return None


    def detect_port(self):
        try:
            self.failed_ports.clear()  # 🔄 Clear on every retry
            self.COM_PORT = self.AssignSerialPort()
        except Exception as e:
            print(f"[Error] Port detection failed: {e}")
            self.COM_PORT = None
        finally:
            QtCore.QMetaObject.invokeMethod(self, "update_port_status", QtCore.Qt.QueuedConnection)

    @QtCore.pyqtSlot()
    def update_port_status(self):
        self.refresh_button.setEnabled(True)
        self.progress_bar.hide()
        print(f"[Status] COM_PORT: {self.COM_PORT}")

        if self.COM_PORT:
            if self.ser and self.ser.port == self.COM_PORT and self.ser.is_open:
                print("[Info] Port already open and in use.")
                self.status_label.setText(f"✅ Transceiver Ready: {self.COM_PORT}")
                self.status_label.setStyleSheet("color: #006400;")
            else:
                try:
                    self.ser = serial.Serial(self.COM_PORT, 115200, timeout=1)
                    self.status_label.setText(f"✅ Transceiver Found: {self.COM_PORT}")
                    self.status_label.setStyleSheet("color: #006400;")
                    self.auto_refresh_timer.stop()
                    self.output_text.appendPlainText(f"✅ Port {self.COM_PORT} reconnected.\n")
                    
                    # 👇 Print Welcome message on main page
                    self.output_text.appendPlainText("📡 Welcome to IWM\n")
                    
                except Exception as e:
                    self.ser = None
                    self.status_label.setText(f"❌ Failed to open {self.COM_PORT}:\n{e}")
                    self.status_label.setStyleSheet("color: #B22222;")
        else:
            self.status_label.setText("❌ No suitable transceiver found.")
            self.status_label.setStyleSheet("color: #B22222;")


    def resume_auto_refresh(self):
        if not self.auto_refresh_timer.isActive():
            self.auto_refresh_timer.start(2000)

    def auto_refresh_ports(self):
        # Close port before refreshing
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
                print(f"[Info] Closed port {self.ser.port} before rescan.")
            except Exception as e:
                print(f"[Warning] Failed to close port: {e}")

        # Always reset the COM port and failed ports
        self.COM_PORT = None
        self.failed_ports.clear()

        self.status_label.setText("🔍 Scanning ports...")
        self.status_label.setStyleSheet("color: orange;")
        self.progress_bar.show()
        self.refresh_button.setEnabled(False)

        # Start the detection in a new thread
        threading.Thread(target=self.detect_port, daemon=True).start()


    def validate_fields(self):
        required = ["ssid", "EAP_PASSWORD", "UID"]
        missing = [self.fields[f] for f in required if not self.entries[f].text().strip()]
        if missing:
            QtWidgets.QMessageBox.warning(self, "Validation Error", "Please fill in:\n- " + "\n- ".join(missing))
            return False
        return True

    def send_calibration_only(self):
        if not self.ser or not self.ser.isOpen():
            QtWidgets.QMessageBox.critical(self, "Error", "Transceiver not connected.")
            return
        cal_value = self.cal_input.text().strip()
        try:
            float(cal_value)
        except ValueError:
            QtWidgets.QMessageBox.warning(self, "Validation Error", "Calibration must be numeric.")
            return
        try:
            self.ser.write(f"cal,{cal_value}\r\n".encode())
            time.sleep(0.2)
            self.config["Calibration"] = cal_value
            save_config(self.config)
            self.output_text.appendPlainText(f"✅ Calibration ({cal_value}) updated and saved.")
        except Exception as e:
            reply = QtWidgets.QMessageBox.question(
                self, "Error", f"Failed to update calibration:\n{e}\n\nRetry?",
                QtWidgets.QMessageBox.Retry | QtWidgets.QMessageBox.Cancel
            )
            if reply == QtWidgets.QMessageBox.Retry:
                self.send_calibration_only()

    def send_timezone_only(self):
        if not self.ser or not self.ser.isOpen():
            QtWidgets.QMessageBox.critical(self, "Error", "Transceiver not connected.")
            return
        try:
            tz_name = self.timezone_combo.currentText()
            tz = pytz.timezone(tz_name)
            localized_dt = tz.localize(datetime.now(), is_dst=None)
            offset_sec = localized_dt.utcoffset().total_seconds()
            gmt_offset = int(offset_sec // 3600)
            self.ser.write(f"gmt,{gmt_offset}\r\n".encode())
            time.sleep(0.2)
            self.config["Timezone"] = tz_name
            save_config(self.config)
            self.output_text.appendPlainText(f"✅ Timezone ({tz_name}) updated and saved.")
        except Exception as e:
            reply = QtWidgets.QMessageBox.question(
                self, "Error", f"Failed to update timezone:\n{e}\n\nRetry?",
                QtWidgets.QMessageBox.Retry | QtWidgets.QMessageBox.Cancel
            )
            if reply == QtWidgets.QMessageBox.Retry:
                self.send_timezone_only()

    def save_and_upload(self):
        if not self.validate_fields():
            return
        for key in self.fields:
            if key == "WPA_Encryption":
                self.config[key] = self.entries[key].currentText()
            else:
                self.config[key] = self.entries[key].text().strip()
        if self.ser and self.ser.isOpen():
            try:
                upload_config = {k: v for k, v in self.config.items() if k not in ["Calibration", "Timezone"]}
                upload_command = "configfile,upload," + "\r".join(f"{k}:{v}" for k, v in upload_config.items()) + "\r\n"
                self.ser.write(upload_command.encode())
                time.sleep(0.2)
                save_config(self.config)
                self.output_text.appendPlainText("✅ Config uploaded and saved locally.")
                self.status_label.setText("✅ Config uploaded successfully.")
                self.status_label.setStyleSheet("color: green;")
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", f"Failed to upload config:\n{e}")
        else:
            QtWidgets.QMessageBox.critical(self, "Error", "Transceiver not connected.")

    def send_data1(self):
        if self.ser and self.ser.isOpen():
            try:
                self.ser.write(b"configfile,transfer,\n")
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", f"Failed to send command:\n{e}")
        else:
            QtWidgets.QMessageBox.critical(self, "Error", "Transceiver not connected.")

    @QtCore.pyqtSlot()
    def handle_disconnection(self):
        self.status_label.setText("❌ Transceiver disconnected.")
        self.status_label.setStyleSheet("color: #B22222;")
        self.COM_PORT = None
        try:
            if self.ser:
                self.ser.close()
        except Exception as e:
            print(f"[Warning] Failed to close port: {e}")
        finally:
            self.ser = None
        QtCore.QTimer.singleShot(5000, self.resume_auto_refresh)

    def read_sensor_loop(self):
        while True:
            if self.ser and self.ser.isOpen() and self.reading_active:
                try:
                    line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                    if line:
                        QtCore.QMetaObject.invokeMethod(
                            self.output_text, "appendPlainText",
                            QtCore.Qt.QueuedConnection,
                            QtCore.Q_ARG(str, line)
                        )
                except Exception:
                    QtCore.QMetaObject.invokeMethod(self, "handle_disconnection", QtCore.Qt.QueuedConnection)
            elif self.ser and not self.ser.isOpen():
                QtCore.QMetaObject.invokeMethod(self, "handle_disconnection", QtCore.Qt.QueuedConnection)
            time.sleep(0.5)

    def stop_reading(self):
        self.reading_active = False
        self.output_text.appendPlainText("⏸️ Sensor output paused.\n")

    def restart_reading(self):
        if not self.ser or not self.ser.isOpen():
            QtWidgets.QMessageBox.critical(self, "Error", "Transceiver not connected.")
            return
        self.reading_active = True
        self.output_text.appendPlainText("▶️ Sensor output resumed.\n")

    def closeEvent(self, event):
        if self.ser and self.ser.isOpen():
            self.ser.close()
        event.accept()

    def load_stylesheet(self):
        return """
        #MainTitle {
            font-size: 48px;
            font-weight: bold;
        }
        QWidget {
            background-color: #f1f5fa;
            font-family: 'Segoe UI', sans-serif;
            font-size: 24px;
        }
        QGroupBox {
            border: 2px solid #ccc;
            border-radius: 12px;
            padding: 24px 18px 18px 18px;
            margin-top: 20px;
            background-color: #ffffff;
        }
        QGroupBox::title {
            font-size: 22px;
            font-weight: bold;
            padding: 12px 10px 6px 10px;
            subcontrol-origin: margin;
            subcontrol-position: top left;
        }
        QLabel {
            font-size: 24px;
        }
        QLineEdit, QComboBox {
            min-height: 27px;
            padding: 8px;
            border-radius: 8px;
            border: 1px solid #aaa;
        }
        QPushButton {
            padding: 8px;
            border-radius: 8px;
            font-weight: bold;
            background-color: #0078d7;
            color: white;
        }
        QPushButton:hover {
            background-color: #005fa1;
        }
        """

# --- Updated run_app() with loading screen ---
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel, QProgressBar,
    QGraphicsDropShadowEffect
)
from PyQt5.QtGui import QFont, QColor
from PyQt5.QtCore import Qt, QTimer
import sys

def run_app():
    print("✅ Script started")
    app = QApplication(sys.argv)

    # Splash screen window
    splash = QWidget()
    splash.setFixedSize(700, 460)
    splash.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
    splash.setAttribute(Qt.WA_TranslucentBackground)

    # Container with gradient background & rounded corners
    container = QWidget(splash)
    container.setStyleSheet("""
        QWidget {
            background-color: qlineargradient(
                x1: 0, y1: 0, x2: 0, y2: 1,
                stop: 0 #003366,
                stop: 1 #0059b3
            );
            border-radius: 24px;
        }
        QLabel {
            background: transparent;
            color: white;
        }
    """)
    container.setGeometry(0, 0, 700, 460)

    # Drop shadow effect for container
    shadow = QGraphicsDropShadowEffect()
    shadow.setBlurRadius(40)
    shadow.setColor(QColor(0, 0, 0, 90))
    shadow.setOffset(0, 10)
    container.setGraphicsEffect(shadow)

    # Layout
    layout = QVBoxLayout(container)
    layout.setContentsMargins(40, 40, 40, 30)
    layout.setSpacing(15)
    layout.setAlignment(Qt.AlignCenter)
    layout.setSizeConstraint(QVBoxLayout.SetMinimumSize)

    # Title
    title = QLabel("🚮 Innovative Waste Management")
    title.setAlignment(Qt.AlignCenter)
    title.setFont(QFont("Segoe UI Semibold", 26))
    title.setStyleSheet("color: #FFFFFF;")  # Pure white
    title.setWordWrap(True)

    # Subtitle
    subtitle = QLabel("⚙️ Smart Scale Configuration Editor")
    subtitle.setAlignment(Qt.AlignCenter)
    subtitle.setFont(QFont("Segoe UI", 16))
    subtitle.setStyleSheet("color: #C5D9FF; font-style: italic;")  # Light blue italic
    subtitle.setWordWrap(True)

    # Progress bar with bright blue chunk
    progress = QProgressBar()
    progress.setFixedHeight(16)
    progress.setRange(0, 0)
    progress.setTextVisible(False)
    progress.setStyleSheet("""
        QProgressBar {
            background-color: rgba(255, 255, 255, 0.2);
            border: none;
            border-radius: 8px;
        }
        QProgressBar::chunk {
            background-color: #66b3ff;
            border-radius: 8px;
        }
    """)

    # Status label
    status = QLabel("⏳ Initializing... Please wait")
    status.setAlignment(Qt.AlignCenter)
    status.setFont(QFont("Segoe UI Italic", 14))
    status.setStyleSheet("color: #A8C6FF;")  # Soft blue
    status.setWordWrap(True)

    # Footer label
    footer = QLabel("👨‍💻 Scott Read & Akash • Innovative Waste Management 2025")
    footer.setAlignment(Qt.AlignCenter)
    footer.setFont(QFont("Segoe UI Light", 11))
    footer.setStyleSheet("color: #9BBEFF;")  # Pale blue
    footer.setWordWrap(True)

    # Add widgets to layout
    layout.addWidget(title)
    layout.addWidget(subtitle)
    layout.addSpacing(20)
    layout.addWidget(progress)
    layout.addWidget(status)
    layout.addStretch()
    layout.addWidget(footer)

    splash.show()

    def launch_main():
        splash.close()
        window = ScaleConfigurator()
        window.show()

    QTimer.singleShot(3000, launch_main)

    sys.exit(app.exec_())

if __name__ == "__main__":
    run_app()