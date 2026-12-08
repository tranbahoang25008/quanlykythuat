// Vercel Serverless API (/api/auth) — Multi-Device Registration, 1-Click Admin Approval & RBAC
// Zero external npm dependencies — uses built-in Node.js `crypto` and `fetch`.
// Stores user directory safely in your GitHub repo (`cloud_state/users.json`) using GITHUB_TOKEN.

const crypto = require("crypto");

const DEFAULT_REPO = "tranbahoang25008/quanlykythuat";
const DEFAULT_BRANCH = "main";
const USERS_FILE = "cloud_state/users.json";

const ROLE_PRESETS = {
  admin: {
    label: "Quản trị viên",
    perms: {
      viewDashboard: true,
      viewDevices: true,
      viewSafety: true,
      viewAssets: true,
      exportExcel: true,
      syncSheet: true,
      editReports: true,
      manageUsers: true,
    },
  },
  kythuat: {
    label: "Kỹ thuật viên",
    perms: {
      viewDashboard: true,
      viewDevices: true,
      viewSafety: true,
      viewAssets: true,
      exportExcel: true,
      syncSheet: true,
      editReports: true,
      manageUsers: false,
    },
  },
  qlvh: {
    label: "Tổ QLVH",
    perms: {
      viewDashboard: true,
      viewDevices: true,
      viewSafety: true,
      viewAssets: false,
      exportExcel: true,
      syncSheet: true,
      editReports: false,
      manageUsers: false,
    },
  },
  viewer: {
    label: "Chỉ xem",
    perms: {
      viewDashboard: true,
      viewDevices: true,
      viewSafety: true,
      viewAssets: false,
      exportExcel: false,
      syncSheet: false,
      editReports: false,
      manageUsers: false,
    },
  },
};

function normUser(u) {
  return String(u || "").trim().toLowerCase();
}

function sha256(str) {
  return crypto.createHash("sha256").update(String(str || ""), "utf8").digest("hex");
}

function hashPassword(password, salt) {
  return sha256(`${salt}:${password}:QLKT_BL_V1`);
}

function getSecret() {
  return (
    process.env.AUTH_SECRET ||
    process.env.GITHUB_TOKEN ||
    "qlkt_binhluc_default_signing_secret_2026"
  );
}

function signToken(payload) {
  const data = Buffer.from(JSON.stringify(payload), "utf8").toString("base64url");
  const sig = crypto.createHmac("sha256", getSecret()).update(data).digest("base64url");
  return `${data}.${sig}`;
}

function verifyToken(token) {
  if (!token || !token.includes(".")) return null;
  const [data, sig] = token.split(".");
  const expected = crypto.createHmac("sha256", getSecret()).update(data).digest("base64url");
  if (sig !== expected) return null;
  try {
    const payload = JSON.parse(Buffer.from(data, "base64url").toString("utf8"));
    if (payload.exp && Date.now() > payload.exp) return null;
    return payload;
  } catch (_) {
    return null;
  }
}

function defaultAdminUser() {
  const salt = "qlkt_admin_hoangtb_2026";
  return {
    id: "u_admin_hoangtb",
    username: "npc\\HoangTB",
    usernameKey: "npc\\hoangtb",
    fullName: "Trần Bá Hoàng (Admin)",
    unit: "Phòng Kỹ thuật - ĐL Bình Lục",
    contact: "",
    role: "admin",
    perms: { ...ROLE_PRESETS.admin.perms },
    status: "approved",
    salt,
    passwordHash: hashPassword("123456789", salt),
    createdAt: "2026-12-08T00:00:00Z",
    approvedAt: "2026-12-08T00:00:00Z",
    approvedBy: "system",
    isSuperAdmin: true,
  };
}

function sanitizeUser(u) {
  return {
    id: u.id,
    username: u.username,
    fullName: u.fullName,
    unit: u.unit || "",
    contact: u.contact || "",
    role: u.role || "viewer",
    perms: u.perms || { ...ROLE_PRESETS[u.role || "viewer"].perms },
    status: u.status || "pending",
    createdAt: u.createdAt || "",
    approvedAt: u.approvedAt || "",
    approvedBy: u.approvedBy || "",
    isSuperAdmin: !!u.isSuperAdmin,
  };
}

function getGhConfig() {
  return {
    token: (process.env.GITHUB_TOKEN || "").trim(),
    repo: (process.env.GITHUB_REPO || DEFAULT_REPO).trim(),
    branch: (process.env.GITHUB_BRANCH || DEFAULT_BRANCH).trim(),
  };
}

function ghHeaders(token) {
  return {
    Authorization: `Bearer ${token}`,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json",
    "User-Agent": "dlbl-quanlykythuat-vercel-api",
  };
}

async function loadUsersStore() {
  const { token, repo, branch } = getGhConfig();
  if (!token) {
    return { configured: false, sha: null, users: [defaultAdminUser()] };
  }
  const url = `https://api.github.com/repos/${repo}/contents/${USERS_FILE}?ref=${encodeURIComponent(branch)}`;
  const resp = await fetch(url, { headers: ghHeaders(token) });
  if (resp.status === 404) {
    return { configured: true, sha: null, users: [defaultAdminUser()] };
  }
  if (!resp.ok) {
    const txt = await resp.text();
    throw new Error(`GitHub read error (${resp.status}): ${txt.slice(0, 180)}`);
  }
  const meta = await resp.json();
  const decoded = Buffer.from(meta.content || "", "base64").toString("utf8");
  let parsed = { users: [] };
  try {
    parsed = JSON.parse(decoded);
  } catch (_) {}
  const users = Array.isArray(parsed.users) ? parsed.users : [];
  if (!users.some((u) => normUser(u.username) === "npc\\hoangtb")) {
    users.unshift(defaultAdminUser());
  }
  return { configured: true, sha: meta.sha, users };
}

async function saveUsersStore(users, sha, message) {
  const { token, repo, branch } = getGhConfig();
  if (!token) {
    throw new Error("Chưa cấu hình biến môi trường GITHUB_TOKEN trên Vercel.");
  }
  const url = `https://api.github.com/repos/${repo}/contents/${USERS_FILE}`;
  const content = Buffer.from(
    JSON.stringify({ updatedAt: new Date().toISOString(), users }, null, 2),
    "utf8"
  ).toString("base64");
  const body = {
    message: message || "Update QLKT users state",
    content,
    branch,
  };
  if (sha) body.sha = sha;

  const resp = await fetch(url, {
    method: "PUT",
    headers: ghHeaders(token),
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    const txt = await resp.text();
    throw new Error(`GitHub write error (${resp.status}): ${txt.slice(0, 180)}`);
  }
  return resp.json();
}

function sendJson(res, status, obj) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.setHeader("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0");
  res.end(JSON.stringify(obj));
}

async function parseBody(req) {
  if (req.body && typeof req.body === "object") return req.body;
  return new Promise((resolve) => {
    let raw = "";
    req.on("data", (chunk) => (raw += chunk));
    req.on("end", () => {
      try { resolve(raw ? JSON.parse(raw) : {}); } catch (_) { resolve({}); }
    });
  });
}

function getBearer(req) {
  const auth = req.headers.authorization || req.headers.Authorization || "";
  if (auth.startsWith("Bearer ")) return auth.slice(7).trim();
  return "";
}

module.exports = async (req, res) => {
  try {
    const method = req.method || "GET";
    const urlObj = new URL(req.url, "http://localhost");
    const action = urlObj.searchParams.get("action") || "";

    // GET ?action=status -> check whether Cloud multi-device storage is configured
    if (method === "GET" && action === "status") {
      const { token, repo } = getGhConfig();
      return sendJson(res, 200, {
        ok: true,
        cloudConfigured: !!token,
        repo,
      });
    }

    const body = method === "POST" ? await parseBody(req) : {};
    const act = action || body.action || "";

    // 1. LOGIN
    if (act === "login") {
      const username = String(body.username || "").trim();
      const password = String(body.password || "");
      if (!username || !password) {
        return sendJson(res, 400, { ok: false, error: "Vui lòng nhập đầy đủ tài khoản và mật khẩu." });
      }
      const store = await loadUsersStore();
      const key = normUser(username);
      const user = store.users.find((u) => normUser(u.username) === key);
      if (!user) {
        return sendJson(res, 401, { ok: false, error: "Tài khoản không tồn tại." });
      }
      if (hashPassword(password, user.salt) !== user.passwordHash) {
        return sendJson(res, 401, { ok: false, error: "Mật khẩu không chính xác." });
      }
      if (user.status === "pending") {
        return sendJson(res, 403, {
          ok: false,
          code: "PENDING",
          error: "Tài khoản của bạn đang chờ Quản trị viên (npc\\HoangTB) phê duyệt. Vui lòng thử đăng nhập lại sau khi được duyệt.",
        });
      }
      if (user.status === "rejected") {
        return sendJson(res, 403, { ok: false, code: "REJECTED", error: "Yêu cầu đăng ký tài khoản này không được phê duyệt." });
      }
      if (user.status === "locked") {
        return sendJson(res, 403, { ok: false, code: "LOCKED", error: "Tài khoản đang bị tạm khóa. Liên hệ Quản trị viên." });
      }

      const token = signToken({
        uid: user.id,
        username: user.username,
        role: user.role,
        exp: Date.now() + 7 * 24 * 3600 * 1000,
      });
      return sendJson(res, 200, {
        ok: true,
        cloudConfigured: store.configured,
        token,
        user: sanitizeUser(user),
      });
    }

    // 2. REGISTER (Self-service -> status: pending)
    if (act === "register") {
      const username = String(body.username || "").trim();
      const fullName = String(body.fullName || "").trim();
      const unit = String(body.unit || "").trim();
      const contact = String(body.contact || "").trim();
      const password = String(body.password || "");

      if (!username || !fullName || password.length < 6) {
        return sendJson(res, 400, {
          ok: false,
          error: "Vui lòng nhập Tên đăng nhập, Họ tên và Mật khẩu tối thiểu 6 ký tự.",
        });
      }
      const store = await loadUsersStore();
      if (!store.configured) {
        return sendJson(res, 503, {
          ok: false,
          code: "NO_CLOUD",
          error: "Hệ thống chưa gắn GITHUB_TOKEN trên Vercel nên chưa lưu được đăng ký đa thiết bị.",
        });
      }
      const key = normUser(username);
      if (store.users.some((u) => normUser(u.username) === key)) {
        return sendJson(res, 409, { ok: false, error: `Tên đăng nhập "${username}" đã tồn tại.` });
      }

      const salt = crypto.randomBytes(12).toString("hex");
      const newUser = {
        id: "u_" + crypto.randomBytes(6).toString("hex"),
        username,
        usernameKey: key,
        fullName,
        unit,
        contact,
        role: "viewer",
        perms: { ...ROLE_PRESETS.viewer.perms },
        status: "pending",
        salt,
        passwordHash: hashPassword(password, salt),
        createdAt: new Date().toISOString(),
        approvedAt: "",
        approvedBy: "",
        isSuperAdmin: false,
      };
      store.users.push(newUser);
      await saveUsersStore(store.users, store.sha, `Register user ${username}`);
      return sendJson(res, 200, {
        ok: true,
        message: "Đăng ký thành công! Tài khoản đang chờ Admin duyệt — sau khi được duyệt bạn chỉ cần đăng nhập trực tiếp.",
        user: sanitizeUser(newUser),
      });
    }

    // All actions below require a valid session token
    const session = verifyToken(getBearer(req));
    if (!session) {
      return sendJson(res, 401, { ok: false, error: "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại." });
    }

    const store = await loadUsersStore();
    const actor = store.users.find((u) => u.id === session.uid && u.status === "approved");
    if (!actor) {
      return sendJson(res, 401, { ok: false, error: "Tài khoản không còn hiệu lực." });
    }

    // 3. ME (Refresh current user's live permissions)
    if (act === "me") {
      return sendJson(res, 200, {
        ok: true,
        cloudConfigured: store.configured,
        user: sanitizeUser(actor),
        pendingCount: actor.perms && actor.perms.manageUsers
          ? store.users.filter((u) => u.status === "pending").length
          : 0,
      });
    }

    // 4. CHANGE OWN PASSWORD
    if (act === "changePassword") {
      const oldPassword = String(body.oldPassword || "");
      const newPassword = String(body.newPassword || "");
      if (newPassword.length < 6) {
        return sendJson(res, 400, { ok: false, error: "Mật khẩu mới phải có ít nhất 6 ký tự." });
      }
      if (hashPassword(oldPassword, actor.salt) !== actor.passwordHash) {
        return sendJson(res, 400, { ok: false, error: "Mật khẩu hiện tại không đúng." });
      }
      if (!store.configured) {
        return sendJson(res, 503, { ok: false, error: "Chưa cấu hình GITHUB_TOKEN trên Vercel để lưu mật khẩu Cloud." });
      }
      actor.salt = crypto.randomBytes(12).toString("hex");
      actor.passwordHash = hashPassword(newPassword, actor.salt);
      await saveUsersStore(store.users, store.sha, `Password changed by ${actor.username}`);
      return sendJson(res, 200, { ok: true, message: "Đổi mật khẩu thành công!" });
    }

    // Admin-only actions below
    if (!(actor.role === "admin" || (actor.perms && actor.perms.manageUsers))) {
      return sendJson(res, 403, { ok: false, error: "Bạn không có quyền quản trị tài khoản." });
    }

    // 5. LIST USERS
    if (act === "listUsers") {
      return sendJson(res, 200, {
        ok: true,
        cloudConfigured: store.configured,
        users: store.users.map(sanitizeUser),
      });
    }

    if (!store.configured) {
      return sendJson(res, 503, {
        ok: false,
        code: "NO_CLOUD",
        error: "Cần thêm biến môi trường GITHUB_TOKEN trên Vercel để lưu thao tác quản trị đa thiết bị.",
      });
    }

    // 6. APPROVE / REJECT / LOCK / UNLOCK
    if (act === "setStatus") {
      const target = store.users.find((u) => u.id === body.userId);
      if (!target) return sendJson(res, 404, { ok: false, error: "Không tìm thấy tài khoản." });
      if (target.isSuperAdmin && body.status !== "approved") {
        return sendJson(res, 400, { ok: false, error: "Không thể khóa hoặc từ chối tài khoản Quản trị gốc." });
      }
      target.status = body.status;
      if (body.role && ROLE_PRESETS[body.role]) {
        target.role = body.role;
        target.perms = { ...ROLE_PRESETS[body.role].perms };
      }
      if (body.status === "approved") {
        target.approvedAt = new Date().toISOString();
        target.approvedBy = actor.username;
      }
      await saveUsersStore(store.users, store.sha, `Set status ${target.username} -> ${target.status}`);
      return sendJson(res, 200, { ok: true, users: store.users.map(sanitizeUser) });
    }

    // 7. UPDATE ROLE & GRANULAR PERMISSIONS
    if (act === "updatePermissions") {
      const target = store.users.find((u) => u.id === body.userId);
      if (!target) return sendJson(res, 404, { ok: false, error: "Không tìm thấy tài khoản." });
      if (target.isSuperAdmin) {
        return sendJson(res, 400, { ok: false, error: "Tài khoản Quản trị gốc luôn giữ toàn quyền." });
      }
      if (body.role && ROLE_PRESETS[body.role]) {
        target.role = body.role;
      }
      if (body.perms && typeof body.perms === "object") {
        target.perms = { ...ROLE_PRESETS[target.role || "viewer"].perms, ...body.perms };
      } else if (body.role && ROLE_PRESETS[body.role]) {
        target.perms = { ...ROLE_PRESETS[body.role].perms };
      }
      await saveUsersStore(store.users, store.sha, `Update perms for ${target.username}`);
      return sendJson(res, 200, { ok: true, users: store.users.map(sanitizeUser) });
    }

    // 8. ADMIN CREATE USER DIRECTLY
    if (act === "createUser") {
      const username = String(body.username || "").trim();
      const fullName = String(body.fullName || "").trim();
      const unit = String(body.unit || "").trim();
      const password = String(body.password || "");
      const role = ROLE_PRESETS[body.role] ? body.role : "viewer";
      if (!username || !fullName || password.length < 6) {
        return sendJson(res, 400, { ok: false, error: "Nhập đầy đủ Tên đăng nhập, Họ tên và Mật khẩu (≥6 ký tự)." });
      }
      const key = normUser(username);
      if (store.users.some((u) => normUser(u.username) === key)) {
        return sendJson(res, 409, { ok: false, error: `Tài khoản "${username}" đã tồn tại.` });
      }
      const salt = crypto.randomBytes(12).toString("hex");
      store.users.push({
        id: "u_" + crypto.randomBytes(6).toString("hex"),
        username,
        usernameKey: key,
        fullName,
        unit,
        contact: String(body.contact || "").trim(),
        role,
        perms: { ...ROLE_PRESETS[role].perms },
        status: "approved",
        salt,
        passwordHash: hashPassword(password, salt),
        createdAt: new Date().toISOString(),
        approvedAt: new Date().toISOString(),
        approvedBy: actor.username,
        isSuperAdmin: false,
      });
      await saveUsersStore(store.users, store.sha, `Admin created user ${username}`);
      return sendJson(res, 200, { ok: true, users: store.users.map(sanitizeUser) });
    }

    // 9. ADMIN RESET USER PASSWORD
    if (act === "resetPassword") {
      const target = store.users.find((u) => u.id === body.userId);
      const newPassword = String(body.newPassword || "");
      if (!target) return sendJson(res, 404, { ok: false, error: "Không tìm thấy tài khoản." });
      if (newPassword.length < 6) return sendJson(res, 400, { ok: false, error: "Mật khẩu mới tối thiểu 6 ký tự." });
      target.salt = crypto.randomBytes(12).toString("hex");
      target.passwordHash = hashPassword(newPassword, target.salt);
      await saveUsersStore(store.users, store.sha, `Reset password for ${target.username}`);
      return sendJson(res, 200, { ok: true, message: `Đã đặt lại mật khẩu cho ${target.username}.` });
    }

    // 10. DELETE USER
    if (act === "deleteUser") {
      const idx = store.users.findIndex((u) => u.id === body.userId);
      if (idx < 0) return sendJson(res, 404, { ok: false, error: "Không tìm thấy tài khoản." });
      if (store.users[idx].isSuperAdmin) {
        return sendJson(res, 400, { ok: false, error: "Không thể xóa tài khoản Quản trị gốc." });
      }
      const removed = store.users.splice(idx, 1)[0];
      await saveUsersStore(store.users, store.sha, `Delete user ${removed.username}`);
      return sendJson(res, 200, { ok: true, users: store.users.map(sanitizeUser) });
    }

    return sendJson(res, 400, { ok: false, error: "Hành động không hợp lệ." });
  } catch (err) {
    return sendJson(res, 500, { ok: false, error: err.message || "Lỗi máy chủ nội bộ." });
  }
};
