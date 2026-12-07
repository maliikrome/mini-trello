
// 1. Set the minimum due date to today
document.getElementById("due-date").min =
    new Date().toISOString().split("T")[0];


// 2. Get the HTML elements
const taskform = document.getElementById("task-form");
const cardTemplate = document.getElementById("task-card-template");
const taskbtn = document.getElementById("add-task-btn");
const dialog = document.getElementById("dialog");
const cancelbtn = document.getElementById("cancel-button");

const todoList = document.getElementById("todo-list");
const progressList = document.getElementById("in-progress-column");
const doneList = document.getElementById("done-column");



// 3. Create an array to store our tasks
let tasks = [];
let editingTaskId = null;

// POST HTTP
async function saveTasks(task) {

    const response = await fetch(
        "http://127.0.0.1:8000/api/tasks/",
        {
            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify(task)
        }
    );

    // Read Django's response
    const data = await response.json();

    // Check whether Django accepted the task
    if (!response.ok) {
        console.log("Django rejected the task:", data);
      
    }

    return data;
}

//GET HTTP
async function getTasks() {

    const response = await fetch(
        "http://127.0.0.1:8000/api/tasks/",
        {
            method: "GET"
        }
    );

    if (!response.ok) {
        throw new Error("Failed to retrieve tasks");
    }

    const savedTasks = await response.json();

    return savedTasks;
}
// POST a new comment
async function saveComment(taskId, text) {

    const response = await fetch(
        "http://127.0.0.1:8000/api/comments/",
        {
            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                task: taskId,
                text: text
            })
        }
    );

    const data = await response.json();

    if (!response.ok) {
        console.log("Django rejected the comment:", data);
        throw new Error("Failed to save comment");
    }

    return data;
}
async function loadTasks() {

    try {

        tasks = await getTasks();
        renderTasks();

    } catch (error) {

        console.error("Error loading tasks:", error);

        alert("Could not load tasks.");

    }
}
// PATCH HTTP
async function updateTask(taskId, updatedData) {

    const response = await fetch(
        `http://127.0.0.1:8000/api/tasks/${taskId}/`,
        {
            method: "PATCH",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify(updatedData)
        }
    );

    const updatedTask = await response.json();

    if (!response.ok) {
        throw new Error("Failed to update task");
  
    }

    return updatedTask;
}
// DELETE HTTP
async function deleteTask(taskId) {

    const response = await fetch(
        `http://127.0.0.1:8000/api/tasks/${taskId}/`,
        {
            method: "DELETE"
        }
    );

    if (!response.ok) {
        throw new Error("Failed to delete task");
    }
}
// GET comments belonging to a particular task
async function getComments(taskId) {

    const response = await fetch(
        `http://127.0.0.1:8000/api/comments/?task=${taskId}`
    );

    if (!response.ok) {
        throw new Error("Failed to retrieve comments");
    }

    const comments = await response.json();

    return comments;
}
// DELETE a comment
async function deleteComment(commentId, row) {

    try {

        const response = await fetch(
            `http://127.0.0.1:8000/api/comments/${commentId}/`,
            { method: "DELETE" }
        );

        if (!response.ok) {
            throw new Error("Failed to delete comment");
        }

        row.remove();

        const remaining = document.querySelectorAll("#comments-list .comment-row").length;
        updateCommentHeading(new Array(remaining));

        if (remaining === 0) {
            document.getElementById("comments-list").textContent = "No comments yet.";
        }

    } catch (error) {

        console.error("Error deleting comment:", error);
        alert("Could not delete the comment. Please try again.");
    }
}
async function openEditDialog(taskId) {

    const task = tasks.find(function(item) {
        return item.id === taskId;
    });

    editingTaskId = taskId;

    // Fill task information
    document.getElementById("task-title").value = task.title;
    document.getElementById("task-description").value = task.description;
    document.getElementById("task-priority").value = task.priority;
    document.getElementById("task-category").value = task.category;
    document.getElementById("due-date").value = task.due_date;

    // Set dialog heading and button
    document.getElementById("dialog-title").textContent = "Edit Task";
    document.getElementById("save-button").textContent = "Update";

    // Clear previous comment information
    const commentsList = document.getElementById("comments-list");
    commentsList.innerHTML = "";

    document.getElementById("comment-input").value = "";

    try {

        // Fetch comments BEFORE opening the dialog
        const comments = await getComments(taskId);

        // Display comments
        if (comments.length > 0) {

            comments.forEach(function(comment) {

                const row = document.createElement("div");
                row.className = "comment-row";

                const commentElement = document.createElement("p");
                commentElement.className = "comment-item";
                commentElement.textContent = comment.text;

                const deleteButton = document.createElement("button");
                deleteButton.type = "button";
                deleteButton.className = "comment-delete";
                deleteButton.textContent = "\u00d7";
                deleteButton.setAttribute("aria-label", "Delete comment");

                deleteButton.addEventListener("click", function() {
                    deleteComment(comment.id, row);
                });

                commentElement.appendChild(deleteButton);
                row.appendChild(commentElement);
                commentsList.appendChild(row);

            });

        } else {

            commentsList.textContent = "No comments yet.";

        }

        // Set the correct heading
        updateCommentHeading(comments);

    } catch (error) {

        console.error("Error loading comments:", error);

        commentsList.textContent = "Could not load comments.";

        document.getElementById("comment-heading").textContent = "Add comment";
    }

    // Show the comment section
    document.getElementById("comment-section").style.display = "block";

    // Open the dialog only after comments are ready
    dialog.showModal();
}
function updateCommentHeading(comments) {
    const commentHeading = document.getElementById("comment-heading");

    if (comments.length === 0) {
        commentHeading.textContent = "Add comment";
    } else {
        commentHeading.textContent = "Add another comment";
    }
}

// 6. Display tasks on the board
function renderTasks() {

    // Empty all three columns before displaying tasks again
    todoList.innerHTML = "";
    progressList.innerHTML = "";
    doneList.innerHTML = "";

    // Go through every task in the array
    tasks.forEach(function (task) {

        // Make a copy of the card template
        const card = cardTemplate.content.cloneNode(true);

        card.querySelector(".task-title").textContent = task.title;
        card.querySelector(".task-description").textContent = task.description;
        card.querySelector(".task-priority").textContent = task.priority;
        card.querySelector(".task-category").textContent = task.category;
        card.querySelector(".due-date").textContent = "Due: " + task.due_date;

        // Make the card clickable
        const cardElement = card.querySelector(".task-card");

        cardElement.addEventListener("click", function () {
            openEditDialog(task.id);
        });
        // Show Delete button only for completed tasks
        if (task.status === "done") {

            const deleteButton = document.createElement("button");

            deleteButton.textContent = "Delete";
            deleteButton.type = "button";
            deleteButton.className = "delete-task-btn";

            cardElement.appendChild(deleteButton);

            deleteButton.addEventListener("click", async function (event) {

                // Prevent the card's edit event from running
                event.stopPropagation();

                try {

                    // Ask Django to delete the task
                    await deleteTask(task.id);

                    // Remove the task from our JavaScript array
                    tasks = tasks.filter(function (item) {
                        return item.id !== task.id;
                    });

                    // Update the board
                    renderTasks();

                } catch (error) {

                    console.error("Error deleting task:", error);

                    alert("Could not delete task. Please try again.");

                }

            });

        }
        // Make the card draggable
        cardElement.draggable = true;

        // Store the task ID when dragging starts
        cardElement.addEventListener("dragstart", function (event) {
            event.dataTransfer.setData("text/plain", task.id);
        });
        // Put the card in the correct column
        if (task.status === "todo") {
            todoList.appendChild(card);
        }
        else if (task.status === "in_progress") {
            progressList.appendChild(card);
        }
        else if (task.status === "done") {
            doneList.appendChild(card);
        }
    });

    // Update the column counts
    document.querySelectorAll(".column").forEach(function (column) {

        const status = column.dataset.status;

        const count = tasks.filter(function (task) {
            return task.status === status;
        }).length;

        column.querySelector(".count").textContent = count;
    });
}
// Make columns accept dragged cards
document.querySelectorAll(".column").forEach(function (column) {

    // Allow dropping
    column.addEventListener("dragover", function (event) {
        event.preventDefault();
    });

    // Handle the drop
    column.addEventListener("drop",async function (event) {

        event.preventDefault();

        // Get dragged task ID
        const taskId = Number(
            event.dataTransfer.getData("text/plain")
        );

        // Find the task
        const task = tasks.find(function (item) {
            return item.id === taskId;
        });

        // Stop if task wasn't found
        if (!task) {
            console.log("Task not found:", taskId);
            return;
        }

        // Get destination status
        const newStatus = column.dataset.status;

        console.log("Moving task:", task.title);
        console.log("New status:", newStatus);

        // Update task

        
        // Save the new status in Django
        try {
            const updatedTask = await updateTask(taskId, {
                status: newStatus
            });

            // Update the task in our JavaScript array
            const index = tasks.findIndex(function(item) {
                return item.id === taskId;
            });

            tasks[index] = updatedTask;

            // Display the task in its new column
            renderTasks();

        } catch (error) {
            console.error("Error updating task status:", error);
            alert("Could not move task. Please try again.");

            // Reload tasks to show the status saved in the database
            loadTasks();
        }
    });

});
//This part handles form submission
// function delays the execution of the function until user submits
// This part handles form submission
taskform.addEventListener("submit", async function (event){

    event.preventDefault();

    const title = document.getElementById("task-title").value;
    const desc = document.getElementById("task-description").value;
    const priority = document.getElementById("task-priority").value;
    const category = document.getElementById("task-category").value;
    const due_date = document.getElementById("due-date").value;

    if (editingTaskId === null) {

        // Create a new task object
        const task = {
            title: title,
            description: desc,
            priority: priority.toLowerCase(),
            category: category,
            due_date: due_date,
            status: "todo"
        };

        try {

            // Send the task to Django and wait for its response
            const savedTask = await saveTasks(task);

            // Add the task returned by Django to our array
            tasks.push(savedTask);

            // Close and reset the form
            taskform.reset();
            dialog.close();
            renderTasks();
        } catch (error) {

            console.error("Error saving task:", error);
            alert("Could not save task. Please try again.");

        }

} else {

    const updatedData = {
        title: title,
        description: desc,
        priority: priority.toLowerCase(),
        category: category,
        due_date: due_date
    };

    // Get the comment written by the user
    const commentText = document.getElementById("comment-input").value.trim();

    try {

        // First, update the task
        const updatedTask = await updateTask(editingTaskId, updatedData);

        // Find the updated task in our array
        const index = tasks.findIndex(function(item) {
            return item.id === editingTaskId;
        });

        tasks[index] = updatedTask;

        // Save a new comment only if the user wrote something
        if (commentText !== "") {

            await saveComment(editingTaskId, commentText);

        }

        // Update the board
        renderTasks();

        // Reset and close the form
        taskform.reset();
        dialog.close();
        editingTaskId = null;

    } catch (error) {

        console.error("Error updating task or saving comment:", error);

        alert("Could not update task or save comment. Please try again.");

    }

}
});

// 8. Open the dialog for adding a new task
taskbtn.addEventListener("click", function () {

    editingTaskId = null;

    taskform.reset();

    document.getElementById("comment-section").style.display = "none";

    document.getElementById("dialog-title").textContent = "Add Task";
    document.getElementById("save-button").textContent = "Save";

    dialog.showModal();
});


// 9. Close the dialog
cancelbtn.addEventListener("click", function () {
    dialog.close();
});


// 10. Display saved tasks
loadTasks();


// 11. AI assistant chat
const CHAT_URL = "http://127.0.0.1:8000/api/ai/chat/";

const chatMessages = document.getElementById("chat-messages");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatSend = document.getElementById("chat-send");
const chatStatus = document.getElementById("chat-status");
const chatError = document.getElementById("chat-error");
const chatOverlay = document.getElementById("chat-overlay");
const aiAssistantBtn = document.getElementById("ai-assistant-btn");
const chatClose = document.getElementById("chat-close");

let conversationId = null;
const GREETING =
    "What would you like to name your task? \nYou can also tell me the priority, category and due date.";

function openChat() {

    chatOverlay.hidden = false;
        // Greet only when there are no messages yet, so reopening doesn't repeat it
    if (chatMessages.children.length === 0) {
        addChatMessage("assistant", GREETING);
    }
    chatInput.focus();
}

function closeChat() {

    chatOverlay.hidden = true;
    aiAssistantBtn.focus();
}

aiAssistantBtn.addEventListener("click", openChat);
chatClose.addEventListener("click", closeChat);

chatOverlay.addEventListener("click", function (event) {

    if (event.target === chatOverlay) {
        closeChat();
    }
});

document.addEventListener("keydown", function (event) {

    if (event.key === "Escape" && !chatOverlay.hidden) {
        closeChat();
    }
});

function addChatMessage(role, text) {

    const bubble = document.createElement("p");
    bubble.className = "chat-bubble chat-" + role;
    bubble.textContent = text; // server text is never inserted as HTML
    chatMessages.appendChild(bubble);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function showChatError(text) {

    chatError.textContent = text;
    chatError.hidden = false;
}

chatForm.addEventListener("submit", async function (event) {

    event.preventDefault();

    const message = chatInput.value.trim();

    if (!message) {
        return;
    }

    chatError.hidden = true;
    addChatMessage("user", message);

    chatInput.value = "";
    chatInput.disabled = true;
    chatSend.disabled = true;
    chatStatus.hidden = false;

    try {

        const body = { message: message };

        if (conversationId !== null) {
            body.conversation_id = conversationId;
        }

        const response = await fetch(CHAT_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });

        if (response.status === 409) {
            conversationId = null;
            showChatError(
                "This conversation is finished. Send your message again to start a new one."
            );
            return;
        }

        const data = await response.json();

        if (!response.ok) {
            showChatError(data.detail || "The assistant could not answer.");
            return;
        }

        conversationId = data.conversation_id;
        addChatMessage("assistant", data.reply);

        if (data.status === "created") {
            conversationId = null;
            await loadTasks();
            addChatMessage("assistant", GREETING);
        }

    } catch (error) {

        showChatError(
            "Could not reach the assistant. Is the Django server running?"
        );

    } finally {

        chatStatus.hidden = true;
        chatInput.disabled = false;
        chatSend.disabled = false;
        chatInput.focus();
    }
});
