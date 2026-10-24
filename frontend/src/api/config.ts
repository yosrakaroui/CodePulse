const configured = import.meta.env["VITE_API_URL"]?.trim();

export const API_BASE_URL = (configured || "http://localhost:8000/api").replace(/\/+$/, "");
