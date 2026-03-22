# 🧠 StenoAI – Intelligent Speech & Text to Stenography Converter

## 🚀 Overview

StenoAI is an AI-powered web application that converts **speech and text into stenography (shorthand notation)**. It helps stenographers, students, and professionals automate transcription and improve efficiency.

---

## ❗ Problem Statement

Traditional stenography requires extensive training and high typing speed. Manual transcription is time-consuming and prone to errors, especially in real-time environments like courts and journalism.

---

## 💡 Solution

StenoAI uses **AI, speech recognition, and NLP** to:

* Convert **speech → text → stenography**
* Convert **text → stenography**
* Provide **real-time transcription**
* Suggest shorthand using AI

---

## 🎯 Features

* 🔐 User Authentication (Login/Register)
* 📝 Text to Stenography Conversion
* 🎤 Voice to Stenography (AI-based)
* 📂 File Upload (TXT, PDF)
* 📥 Download Output (TXT, PDF, DOCX)
* 📜 Conversion History
* ⚡ Real-Time Court Mode
* 🤖 AI Suggestion Engine
* 🔄 Hybrid Mode (Text + Steno view)
* 🌙 Dark Mode UI

---

## 🧰 Tech Stack

### Frontend + Backend

* Streamlit (Python)

### AI / NLP

* spaCy
* NLTK

### Speech Recognition

* OpenAI Whisper

### Database

* MySQL

### Security

* bcrypt

### File Handling

* PyPDF2
* python-docx

---

## 🏗️ System Architecture

User → Streamlit UI → Speech Recognition → NLP → Steno Engine → Database → Output

---

## ⚙️ Installation

```bash
git clone https://github.com/yourusername/stenoai.git
cd stenoai
pip install -r requirements.txt
streamlit run app.py
```

---

## 🌐 Deployment

Deployed on:

* Streamlit Cloud / Render

---

## 📂 Folder Structure

```
stenoai/
├── app.py
├── database/
├── models/
├── utils/
├── requirements.txt
└── README.md
```

---

## 🔮 Future Scope

* Multilingual stenography
* Mobile application
* Cloud-based real-time transcription

---

## 👩‍💻 Author

Spurthi Halvi

---


