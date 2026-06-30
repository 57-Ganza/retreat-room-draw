const searchInput = document.getElementById("searchInput");
const assignmentTable = document.getElementById("assignmentTable");

if (searchInput && assignmentTable) {
    searchInput.addEventListener("keyup", function () {
        const query = searchInput.value.toLowerCase();
        const rows = assignmentTable.querySelectorAll("tbody tr");

        rows.forEach(row => {
            const participantCell = row.querySelector("td");
            if (!participantCell) return;

            const name = participantCell.textContent.toLowerCase();
            row.style.display = name.includes(query) ? "" : "none";
        });
    });
}
