import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import App from "./App.jsx";
import WeekOneCheckin from "./screens/WeekOneCheckin.jsx";
import CheckinReply from "./screens/CheckinReply.jsx";
import DogProfile from "./screens/DogProfile.jsx";
import ShelterPage from "./screens/ShelterPage.jsx";
import AdminDashboard from "./screens/AdminDashboard.jsx";
import AdminOutreach from "./screens/AdminOutreach.jsx";
import PrintCard from "./screens/PrintCard.jsx";
import ImpactPage from "./screens/ImpactPage.jsx";
import CaseStudy from "./screens/CaseStudy.jsx";
import FoundADog from "./screens/FoundADog.jsx";
import SafetyPage from "./screens/SafetyPage.jsx";
import "./App.css";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/shelter" element={<ShelterPage />} />
        <Route path="/checkin" element={<WeekOneCheckin />} />
        <Route path="/checkin/:sessionId" element={<CheckinReply />} />
        <Route path="/profile/:sessionId" element={<DogProfile />} />
        <Route path="/admin" element={<AdminDashboard />} />
        <Route path="/admin/outreach" element={<AdminOutreach />} />
        <Route path="/print" element={<PrintCard />} />
        <Route path="/impact" element={<ImpactPage />} />
        <Route path="/case-study" element={<CaseStudy />} />
        <Route path="/found-a-dog" element={<FoundADog />} />
        <Route path="/safety" element={<SafetyPage />} />
        <Route path="/*" element={<App />} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>
);
