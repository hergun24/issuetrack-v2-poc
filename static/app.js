/* IssueTrack Lite — static browser UI (AC-7.3, NFR-001..003, SEC-021).
 *
 * All user-controlled text is rendered with textContent / DOM nodes only;
 * no HTML-string injection APIs are used anywhere (SEC-021).
 */
(function () {
  "use strict";

  var TOKEN_KEY = "issuetrack.token";

  var state = {
    token: null,
    user: null,
    workspaces: [],
    activeWorkspace: null,
    projects: [],
    issues: [],
    members: [],
    activeIssue: null,
    comments: []
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function clearNode(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function setStatus(id, text) {
    var el = byId(id);
    if (!el) { return; }
    el.textContent = text || "";
  }

  function setError(id, text) {
    var el = byId(id);
    if (!el) { return; }
    if (text) {
      el.textContent = text;
      el.hidden = false;
    } else {
      el.textContent = "";
      el.hidden = true;
    }
  }

  function formatApiError(payload, status) {
    if (payload && payload.error && typeof payload.error === "object") {
      var code = payload.error.code || "ERROR";
      var message = payload.error.message || "Request failed";
      var text = code + ": " + message;
      if (Array.isArray(payload.error.details) && payload.error.details.length) {
        var parts = payload.error.details.map(function (d) {
          var field = d && d.field ? String(d.field) : "field";
          var reason = d && d.reason ? String(d.reason) : "invalid";
          return field + " " + reason;
        });
        text += " (" + parts.join("; ") + ")";
      }
      return text;
    }
    return "Request failed (HTTP " + status + ")";
  }

  function api(method, path, body) {
    var headers = { "Accept": "application/json" };
    if (state.token) {
      headers["Authorization"] = "Bearer " + state.token;
    }
    var options = { method: method, headers: headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(path, options).then(function (response) {
      if (response.status === 204) {
        return { ok: response.ok, status: 204, data: null };
      }
      return response.text().then(function (raw) {
        var data = null;
        if (raw) {
          try {
            data = JSON.parse(raw);
          } catch (err) {
            data = null;
          }
        }
        return { ok: response.ok, status: response.status, data: data };
      });
    }).catch(function () {
      return { ok: false, status: 0, data: null, networkError: true };
    });
  }

  function errorText(result) {
    if (result.networkError) {
      return "Network error. Please check the server and try again.";
    }
    return formatApiError(result.data, result.status);
  }

  function handleUnauthenticated(result) {
    if (result.status === 401 && state.token) {
      clearSession();
      showAuth("Your session has ended. Please log in again.");
      return true;
    }
    return false;
  }

  function saveToken(token) {
    state.token = token;
    try {
      window.localStorage.setItem(TOKEN_KEY, token);
    } catch (err) {
      /* storage unavailable: session stays in memory only */
    }
  }

  function loadToken() {
    try {
      return window.localStorage.getItem(TOKEN_KEY);
    } catch (err) {
      return null;
    }
  }

  function clearSession() {
    state.token = null;
    state.user = null;
    state.workspaces = [];
    state.activeWorkspace = null;
    state.projects = [];
    state.issues = [];
    state.members = [];
    state.activeIssue = null;
    state.comments = [];
    try {
      window.localStorage.removeItem(TOKEN_KEY);
    } catch (err) {
      /* ignore */
    }
  }

  function showAuth(message) {
    byId("auth-section").hidden = false;
    byId("workspace-section").hidden = true;
    byId("active-workspace-section").hidden = true;
    byId("session-bar").hidden = true;
    byId("session-user").textContent = "";
    setStatus("auth-status", message || "");
    setError("auth-error", "");
  }

  function showWorkspaces() {
    byId("auth-section").hidden = true;
    byId("workspace-section").hidden = false;
    byId("active-workspace-section").hidden = true;
    byId("session-bar").hidden = false;
    byId("session-user").textContent = state.user
      ? state.user.display_name + " (" + state.user.email + ")"
      : "";
  }

  function showActiveWorkspace() {
    byId("auth-section").hidden = true;
    byId("workspace-section").hidden = false;
    byId("active-workspace-section").hidden = false;
    byId("session-bar").hidden = false;
    byId("session-user").textContent = state.user
      ? state.user.display_name + " (" + state.user.email + ")"
      : "";
  }

  function makeCard(titleText, metaLines, actions) {
    var li = document.createElement("li");
    li.className = "card";
    var title = document.createElement("p");
    title.className = "card-title";
    title.textContent = titleText;
    li.appendChild(title);
    (metaLines || []).forEach(function (line) {
      var meta = document.createElement("p");
      meta.className = "card-meta";
      meta.textContent = line;
      li.appendChild(meta);
    });
    if (actions && actions.length) {
      var row = document.createElement("div");
      row.className = "card-actions";
      actions.forEach(function (action) {
        row.appendChild(action);
      });
      li.appendChild(row);
    }
    return li;
  }

  function makeButton(label, onClick, testId) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "link-button";
    button.textContent = label;
    if (testId) {
      button.setAttribute("data-testid", testId);
    }
    button.addEventListener("click", onClick);
    return button;
  }

  function makeEmpty(text) {
    var li = document.createElement("li");
    li.className = "empty-state";
    li.textContent = text;
    return li;
  }

  function memberName(userId) {
    if (!userId) { return "Unassigned"; }
    for (var i = 0; i < state.members.length; i += 1) {
      if (state.members[i].user_id === userId) {
        return state.members[i].display_name;
      }
    }
    return userId;
  }

  function projectName(projectId) {
    for (var i = 0; i < state.projects.length; i += 1) {
      if (state.projects[i].id === projectId) {
        return state.projects[i].name;
      }
    }
    return projectId;
  }

  /* ------------------------------------------------------------------ */
  /* Auth                                                                */
  /* ------------------------------------------------------------------ */

  function onLogin(event) {
    event.preventDefault();
    setError("auth-error", "");
    var email = byId("auth-email").value.trim();
    var password = byId("auth-password").value;
    if (!email || !password) {
      setError("auth-error", "Email and password are required.");
      return;
    }
    setStatus("auth-status", "Logging in...");
    api("POST", "/api/auth/login", { email: email, password: password })
      .then(function (result) {
        if (!result.ok) {
          setStatus("auth-status", "");
          setError("auth-error", errorText(result));
          return;
        }
        saveToken(result.data.token);
        state.user = result.data.user;
        setStatus("auth-status", "Logged in as " + state.user.display_name + ".");
        showWorkspaces();
        loadWorkspaces();
      });
  }

  function onRegister() {
    setError("auth-error", "");
    var email = byId("auth-email").value.trim();
    var password = byId("auth-password").value;
    var displayName = byId("auth-display-name").value.trim();
    if (!email || !password || !displayName) {
      setError("auth-error",
        "Email, password, and display name are required to register.");
      return;
    }
    setStatus("auth-status", "Creating account...");
    api("POST", "/api/auth/register", {
      email: email,
      password: password,
      display_name: displayName
    }).then(function (result) {
      if (!result.ok) {
        setStatus("auth-status", "");
        setError("auth-error", errorText(result));
        return;
      }
      setStatus("auth-status",
        "Account created for " + result.data.email + ". You can log in now.");
      byId("login-button").focus();
    });
  }

  function onLogout() {
    setStatus("workspace-status", "Logging out...");
    api("POST", "/api/auth/logout").then(function () {
      clearSession();
      showAuth("You have been logged out.");
      byId("auth-email").focus();
    });
  }

  /* ------------------------------------------------------------------ */
  /* Workspaces                                                          */
  /* ------------------------------------------------------------------ */

  function loadWorkspaces() {
    setError("workspace-error", "");
    setStatus("workspace-status", "Loading workspaces...");
    return api("GET", "/api/workspaces").then(function (result) {
      if (handleUnauthenticated(result)) { return; }
      if (!result.ok) {
        setStatus("workspace-status", "");
        setError("workspace-error", errorText(result));
        return;
      }
      state.workspaces = result.data.items || [];
      renderWorkspaces();
      setStatus("workspace-status",
        state.workspaces.length
          ? "Loaded " + state.workspaces.length + " workspace(s)."
          : "No workspaces yet. Create one below.");
    });
  }

  function renderWorkspaces() {
    var list = byId("workspace-list");
    clearNode(list);
    if (!state.workspaces.length) {
      list.appendChild(makeEmpty("No workspaces yet."));
      return;
    }
    state.workspaces.forEach(function (ws) {
      var open = makeButton("Open workspace", function () {
        enterWorkspace(ws);
      }, "open-workspace-" + ws.id);
      var card = makeCard(ws.name, ["Role: " + ws.role], [open]);
      var titleButton = makeButton(ws.name, function () {
        enterWorkspace(ws);
      }, "select-workspace-" + ws.id);
      titleButton.className = "card-title-button";
      card.replaceChild(titleButton, card.firstChild);
      list.appendChild(card);
    });
  }

  function onCreateWorkspace(event) {
    event.preventDefault();
    setError("workspace-error", "");
    var name = byId("workspace-name").value.trim();
    if (!name) {
      setError("workspace-error", "Workspace name is required.");
      return;
    }
    setStatus("workspace-status", "Creating workspace...");
    api("POST", "/api/workspaces", { name: name }).then(function (result) {
      if (handleUnauthenticated(result)) { return; }
      if (!result.ok) {
        setStatus("workspace-status", "");
        setError("workspace-error", errorText(result));
        return;
      }
      byId("workspace-name").value = "";
      setStatus("workspace-status", "Workspace created: " + result.data.name + ".");
      loadWorkspaces();
    });
  }

  function enterWorkspace(ws) {
    state.activeWorkspace = ws;
    state.activeIssue = null;
    state.comments = [];
    byId("active-workspace-info").textContent =
      "Workspace: " + ws.name + " (role: " + ws.role + ")";
    setError("active-workspace-error", "");
    setStatus("active-workspace-status", "Entered workspace " + ws.name + ".");
    byId("issue-detail-section").hidden = true;
    showActiveWorkspace();
    loadMembers();
    loadProjects();
    loadIssues();
  }

  /* ------------------------------------------------------------------ */
  /* Members                                                             */
  /* ------------------------------------------------------------------ */

  function loadMembers() {
    if (!state.activeWorkspace) { return Promise.resolve(); }
    return api("GET", "/api/workspaces/" + state.activeWorkspace.id + "/members")
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (result.ok) {
          state.members = result.data.items || [];
        } else {
          state.members = [];
        }
        renderAssigneeOptions();
      });
  }

  function renderAssigneeOptions() {
    var select = byId("issue-assignee");
    clearNode(select);
    var none = document.createElement("option");
    none.value = "";
    none.textContent = "Unassigned";
    select.appendChild(none);
    state.members.forEach(function (member) {
      var option = document.createElement("option");
      option.value = member.user_id;
      option.textContent = member.display_name + " (" + member.role + ")";
      select.appendChild(option);
    });
  }

  /* ------------------------------------------------------------------ */
  /* Projects                                                            */
  /* ------------------------------------------------------------------ */

  function loadProjects() {
    if (!state.activeWorkspace) { return Promise.resolve(); }
    setError("projects-error", "");
    setStatus("projects-status", "Loading projects...");
    return api("GET", "/api/workspaces/" + state.activeWorkspace.id + "/projects")
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("projects-status", "");
          setError("projects-error", errorText(result));
          return;
        }
        state.projects = result.data.items || [];
        renderProjects();
        renderProjectOptions();
        setStatus("projects-status",
          state.projects.length
            ? "Loaded " + state.projects.length + " project(s)."
            : "No projects yet. Create one below.");
      });
  }

  function renderProjects() {
    var list = byId("project-list");
    clearNode(list);
    if (!state.projects.length) {
      list.appendChild(makeEmpty("No projects yet."));
      return;
    }
    state.projects.forEach(function (project) {
      var meta = ["Archived: " + (project.archived ? "yes" : "no")];
      if (project.description) {
        meta.push("Description: " + project.description);
      }
      list.appendChild(makeCard(project.name, meta, []));
    });
  }

  function renderProjectOptions() {
    var select = byId("issue-project");
    clearNode(select);
    var active = state.projects.filter(function (p) { return !p.archived; });
    if (!active.length) {
      var placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = "No active projects";
      select.appendChild(placeholder);
      return;
    }
    active.forEach(function (project) {
      var option = document.createElement("option");
      option.value = project.id;
      option.textContent = project.name;
      select.appendChild(option);
    });
  }

  function onCreateProject(event) {
    event.preventDefault();
    if (!state.activeWorkspace) { return; }
    setError("projects-error", "");
    var name = byId("project-name").value.trim();
    var description = byId("project-description").value.trim();
    if (!name) {
      setError("projects-error", "Project name is required.");
      return;
    }
    var payload = { name: name };
    if (description) {
      payload.description = description;
    }
    setStatus("projects-status", "Creating project...");
    api("POST", "/api/workspaces/" + state.activeWorkspace.id + "/projects", payload)
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("projects-status", "");
          setError("projects-error", errorText(result));
          return;
        }
        byId("project-name").value = "";
        byId("project-description").value = "";
        setStatus("projects-status", "Project created: " + result.data.name + ".");
        loadProjects();
      });
  }

  /* ------------------------------------------------------------------ */
  /* Issues                                                              */
  /* ------------------------------------------------------------------ */

  function loadIssues() {
    if (!state.activeWorkspace) { return Promise.resolve(); }
    setError("issues-error", "");
    setStatus("issues-status", "Loading issues...");
    return api("GET",
      "/api/workspaces/" + state.activeWorkspace.id + "/issues?page_size=100")
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("issues-status", "");
          setError("issues-error", errorText(result));
          return;
        }
        state.issues = result.data.items || [];
        renderIssues();
        setStatus("issues-status",
          state.issues.length
            ? "Loaded " + state.issues.length + " issue(s)."
            : "No issues yet. Create one above.");
      });
  }

  function renderIssues() {
    var list = byId("issue-list");
    clearNode(list);
    if (!state.issues.length) {
      list.appendChild(makeEmpty("No issues yet."));
      return;
    }
    state.issues.forEach(function (issue) {
      var open = makeButton("Open issue", function () {
        openIssue(issue.id);
      }, "open-issue-" + issue.id);
      var meta = [
        "Status: " + issue.status + " | Priority: " + issue.priority +
          " | Type: " + issue.type,
        "Project: " + projectName(issue.project_id) +
          " | Assignee: " + memberName(issue.assignee_id) +
          " | Due: " + (issue.due_date || "none")
      ];
      var card = makeCard(issue.title, meta, [open]);
      var titleButton = makeButton(issue.title, function () {
        openIssue(issue.id);
      }, "select-issue-" + issue.id);
      titleButton.className = "card-title-button";
      card.replaceChild(titleButton, card.firstChild);
      list.appendChild(card);
    });
  }

  function onCreateIssue(event) {
    event.preventDefault();
    if (!state.activeWorkspace) { return; }
    setError("issues-error", "");
    var projectId = byId("issue-project").value;
    var title = byId("issue-title").value.trim();
    var description = byId("issue-description").value.trim();
    var dueDate = byId("issue-due-date").value;
    var assigneeId = byId("issue-assignee").value;
    if (!projectId) {
      setError("issues-error", "Select an active project first.");
      return;
    }
    if (!title) {
      setError("issues-error", "Issue title is required.");
      return;
    }
    var payload = { project_id: projectId, title: title };
    if (description) { payload.description = description; }
    if (dueDate) { payload.due_date = dueDate; }
    if (assigneeId) { payload.assignee_id = assigneeId; }
    setStatus("issues-status", "Creating issue...");
    api("POST", "/api/workspaces/" + state.activeWorkspace.id + "/issues", payload)
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("issues-status", "");
          setError("issues-error", errorText(result));
          return;
        }
        byId("issue-title").value = "";
        byId("issue-description").value = "";
        byId("issue-due-date").value = "";
        byId("issue-assignee").value = "";
        setStatus("issues-status",
          "Issue created: " + result.data.title + " (status " +
          result.data.status + ", priority " + result.data.priority + ").");
        loadIssues();
        openIssue(result.data.id);
      });
  }

  function openIssue(issueId) {
    if (!state.activeWorkspace) { return; }
    setError("issue-detail-error", "");
    setStatus("issue-detail-status", "Loading issue...");
    byId("issue-detail-section").hidden = false;
    api("GET", "/api/workspaces/" + state.activeWorkspace.id + "/issues/" + issueId)
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("issue-detail-status", "");
          setError("issue-detail-error", errorText(result));
          return;
        }
        state.activeIssue = result.data;
        renderIssueDetail();
        byId("issue-status").value = state.activeIssue.status;
        byId("issue-priority").value = state.activeIssue.priority;
        setStatus("issue-detail-status", "Loaded issue " + state.activeIssue.title + ".");
        loadComments();
        byId("issue-detail-heading").focus();
      });
  }

  function renderIssueDetail() {
    var container = byId("issue-detail");
    clearNode(container);
    var issue = state.activeIssue;
    if (!issue) { return; }
    var dl = document.createElement("dl");
    dl.className = "detail-grid";
    var rows = [
      ["Title", issue.title],
      ["Description", issue.description || "none"],
      ["Type", issue.type],
      ["Status", issue.status],
      ["Priority", issue.priority],
      ["Project", projectName(issue.project_id)],
      ["Assignee", memberName(issue.assignee_id)],
      ["Due date", issue.due_date || "none"],
      ["Created", issue.created_at],
      ["Updated", issue.updated_at]
    ];
    rows.forEach(function (row) {
      var dt = document.createElement("dt");
      dt.textContent = row[0];
      var dd = document.createElement("dd");
      dd.textContent = row[1];
      dl.appendChild(dt);
      dl.appendChild(dd);
    });
    container.appendChild(dl);
  }

  function onUpdateIssue(event) {
    event.preventDefault();
    if (!state.activeWorkspace || !state.activeIssue) { return; }
    setError("issue-detail-error", "");
    var status = byId("issue-status").value;
    var priority = byId("issue-priority").value;
    var payload = {};
    if (status !== state.activeIssue.status) { payload.status = status; }
    if (priority !== state.activeIssue.priority) { payload.priority = priority; }
    if (!Object.keys(payload).length) {
      setStatus("issue-detail-status", "No changes to save.");
      return;
    }
    setStatus("issue-detail-status", "Updating issue...");
    api("PATCH",
      "/api/workspaces/" + state.activeWorkspace.id + "/issues/" +
        state.activeIssue.id,
      payload)
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("issue-detail-status", "");
          setError("issue-detail-error", errorText(result));
          return;
        }
        state.activeIssue = result.data;
        renderIssueDetail();
        byId("issue-status").value = state.activeIssue.status;
        byId("issue-priority").value = state.activeIssue.priority;
        setStatus("issue-detail-status",
          "Issue updated: status " + state.activeIssue.status +
          ", priority " + state.activeIssue.priority + ".");
        loadIssues();
      });
  }

  /* ------------------------------------------------------------------ */
  /* Comments                                                            */
  /* ------------------------------------------------------------------ */

  function loadComments() {
    if (!state.activeWorkspace || !state.activeIssue) { return Promise.resolve(); }
    setError("comments-error", "");
    setStatus("comments-status", "Loading comments...");
    return api("GET",
      "/api/workspaces/" + state.activeWorkspace.id + "/issues/" +
        state.activeIssue.id + "/comments?page_size=100")
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("comments-status", "");
          setError("comments-error", errorText(result));
          return;
        }
        state.comments = result.data.items || [];
        renderComments();
        setStatus("comments-status",
          state.comments.length
            ? "Loaded " + state.comments.length + " comment(s)."
            : "No comments yet.");
      });
  }

  function renderComments() {
    var list = byId("comment-list");
    clearNode(list);
    if (!state.comments.length) {
      list.appendChild(makeEmpty("No comments yet."));
      return;
    }
    state.comments.forEach(function (comment) {
      list.appendChild(makeCard(comment.body, [
        "Author: " + memberName(comment.author_id),
        "Time: " + comment.created_at
      ], []));
    });
  }

  function onAddComment(event) {
    event.preventDefault();
    if (!state.activeWorkspace || !state.activeIssue) { return; }
    setError("comments-error", "");
    var body = byId("comment-body").value.trim();
    if (!body) {
      setError("comments-error", "Comment text is required.");
      return;
    }
    setStatus("comments-status", "Adding comment...");
    api("POST",
      "/api/workspaces/" + state.activeWorkspace.id + "/issues/" +
        state.activeIssue.id + "/comments",
      { body: body })
      .then(function (result) {
        if (handleUnauthenticated(result)) { return; }
        if (!result.ok) {
          setStatus("comments-status", "");
          setError("comments-error", errorText(result));
          return;
        }
        byId("comment-body").value = "";
        setStatus("comments-status", "Comment added.");
        loadComments();
      });
  }

  /* ------------------------------------------------------------------ */
  /* Boot                                                                */
  /* ------------------------------------------------------------------ */

  function restoreSession() {
    var token = loadToken();
    if (!token) {
      showAuth("");
      return;
    }
    state.token = token;
    api("GET", "/api/me").then(function (result) {
      if (!result.ok) {
        clearSession();
        showAuth("");
        return;
      }
      state.user = result.data;
      showWorkspaces();
      loadWorkspaces();
    });
  }

  function wireEvents() {
    byId("auth-form").addEventListener("submit", onLogin);
    byId("register-button").addEventListener("click", onRegister);
    byId("logout-button").addEventListener("click", onLogout);
    byId("workspace-form").addEventListener("submit", onCreateWorkspace);
    byId("project-form").addEventListener("submit", onCreateProject);
    byId("issue-form").addEventListener("submit", onCreateIssue);
    byId("issue-update-form").addEventListener("submit", onUpdateIssue);
    byId("comment-form").addEventListener("submit", onAddComment);
  }

  document.addEventListener("DOMContentLoaded", function () {
    wireEvents();
    restoreSession();
  });
})();
