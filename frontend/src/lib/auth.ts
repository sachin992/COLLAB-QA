const TOKEN_KEY = "collabqa_token";
const USER_KEY = "collabqa_user";
const ROLE_KEY = "collabqa_role";

export function saveAuth(userId: string, token: string, role: "user" | "admin") {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, userId);
  localStorage.setItem(ROLE_KEY, role);
}

export function getAuth() {
  return {
    token: localStorage.getItem(TOKEN_KEY) || "",
    userId: localStorage.getItem(USER_KEY) || "",
    role: (localStorage.getItem(ROLE_KEY) || "user") as "user" | "admin",
  };
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  localStorage.removeItem(ROLE_KEY);
}
