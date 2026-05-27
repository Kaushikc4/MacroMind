# MacroMind

<div align="center">

<img src="https://img.shields.io/badge/Python-3.10+-blue?style=for-the-badge&logo=python" />
<img src="https://img.shields.io/badge/Django-Backend-green?style=for-the-badge&logo=django" />
<img src="https://img.shields.io/badge/Streamlit-Frontend-red?style=for-the-badge&logo=streamlit" />
<img src="https://img.shields.io/badge/Status-Active-success?style=for-the-badge" />
<img src="https://img.shields.io/badge/License-MIT-orange?style=for-the-badge" />

### AI-Powered Nutrition Analytics & Calorie Tracking Platform

*Track meals, analyze nutrition, monitor calories, and build healthier habits through an intelligent food journaling system.*

</div>

---

# Table of Contents

* [Overview](#overview)
* [Features](#features)
* [Architecture](#architecture)
* [Tech Stack](#tech-stack)
* [Project Structure](#project-structure)
* [Installation](#installation)
* [Environment Variables](#environment-variables)
* [Running the Project](#running-the-project)
* [Application Workflow](#application-workflow)
* [Screenshots](#screenshots)
* [API & Services](#api--services)
* [Testing](#testing)
* [Future Improvements](#future-improvements)
* [Contributing](#contributing)
* [Author](#author)

---

# Overview

MacroMind is a modern calorie tracking and nutrition intelligence platform built using Django and Streamlit. The application enables users to search foods, monitor calorie intake, maintain meal journals, and gain insights into their daily nutrition.

The platform is designed with a modular and scalable backend architecture, combining clean Django app separation with interactive frontend components powered by Streamlit.

MacroMind focuses on:

* Intelligent nutrition tracking
* User-friendly meal logging
* Nutrition analytics
* Scalable backend design
* AI-ready architecture for future recommendation systems

---

# Features

## Nutrition Tracking

* Daily calorie monitoring
* Meal journaling system
* Nutrition history tracking
* Food-based calorie analysis

## Smart Food Search

* Search foods dynamically
* Nutrition metadata retrieval
* Modular search architecture
* Extendable food database integrations

## Backend Architecture

* Django-powered backend
* Modular application structure
* Environment-based configuration management
* Organized services and middleware layers

## Interactive Frontend

* Streamlit-powered dashboard
* Interactive user interface
* Real-time data display
* Responsive analytics workflow

## Developer-Friendly

* Clean project structure
* Scalable app organization
* Pytest configuration
* Environment variable support

---

# Architecture

```text
┌──────────────────────────────────────────┐
│               Streamlit UI               │
│     Interactive Dashboard & Tracking    │
└──────────────────────────────────────────┘
                    │
                    ▼
┌──────────────────────────────────────────┐
│             Django Backend              │
│     Authentication • Models • APIs      │
└──────────────────────────────────────────┘
                    │
        ┌───────────┴───────────┐
        ▼                       ▼
┌───────────────┐     ┌────────────────┐
│ Food Services │     │ Journal System │
└───────────────┘     └────────────────┘
                    │
                    ▼
┌──────────────────────────────────────────┐
│               Database Layer            │
└──────────────────────────────────────────┘
```

---

# Tech Stack

| Technology          | Purpose                        |
| ------------------- | ------------------------------ |
| Python              | Core programming language      |
| Django              | Backend framework              |
| Streamlit           | Interactive frontend/dashboard |
| SQLite / PostgreSQL | Database                       |
| Pytest              | Testing framework              |
| HTML/CSS            | UI templates                   |
| Git & GitHub        | Version control                |

---

# Project Structure

```bash
MacroMind/
│
├── calorie_tracker/
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
│
├── foods/
│   ├── models.py
│   ├── views.py
│   ├── services/
│   ├── templates/
│   └── search.py
│
├── journal/
│   ├── models.py
│   ├── views.py
│   ├── middleware.py
│   └── templates/
│
├── templates/
├── scripts/
├── streamlit_app.py
├── requirements.txt
├── pytest.ini
└── manage.py
```

---

# Installation

## Clone the Repository

```bash
git clone https://github.com/Kaushikc4/MacroMind.git
cd MacroMind
```

## Create Virtual Environment

```bash
python -m venv venv
```

## Activate Virtual Environment

### Windows

```bash
venv\Scripts\activate
```

### Linux / Mac

```bash
source venv/bin/activate
```

## Install Dependencies

```bash
pip install -r requirements.txt
```

---

# Environment Variables

Create a `.env` file in the root directory.

Example:

```env
SECRET_KEY=your_secret_key
DEBUG=True
OPENAI_API_KEY=your_api_key
```

> Never commit `.env` files or secrets to GitHub.

---

# Running the Project

## Run Django Server

```bash
python manage.py runserver
```

## Run Streamlit Dashboard

```bash
streamlit run streamlit_app.py
```

---

# Application Workflow

```text
User Input
    ↓
Food Search
    ↓
Nutrition Retrieval
    ↓
Meal Logging
    ↓
Calorie Tracking
    ↓
Analytics & Insights
```

---

# Screenshots

Add screenshots here after deployment/UI completion.

Example:

```md
![Dashboard](images/dashboard.png)
```

---

# API & Services

MacroMind uses modular services for:

* Food search and retrieval
* Nutrition processing
* Journal management
* Middleware-based request handling
* Streamlit analytics integration

The architecture is designed to support future integrations including:

* AI-powered meal recommendations
* Nutrition forecasting
* Macro/micronutrient analytics
* Fitness integrations
* Wearable device support

---

# Testing

Run tests using:

```bash
pytest
```

---

# Future Improvements

* AI-based nutrition recommendations
* Personalized calorie planning
* Weekly/monthly analytics dashboards
* Authentication and user profiles
* Cloud deployment support
* REST API integration
* Mobile responsiveness
* Advanced nutrition visualizations

---

# Contributing

Contributions are welcome.

## Steps

1. Fork the repository
2. Create a new feature branch
3. Commit your changes
4. Push the branch
5. Open a Pull Request

---

# Author

## Kaushik C

Software Developer | Machine Learning Engineer | Backend & AI Enthusiast

### Connect

* GitHub: [https://github.com/Kaushikc4](https://github.com/Kaushikc4)
* LinkedIn: Add your LinkedIn profile here

---

<div align="center">

### ⭐ If you found this project useful, consider starring the repository.

</div>
