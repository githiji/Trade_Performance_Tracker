function openTradeReview(card) {
    const modal = document.getElementById("tradeReviewModal");
    const data = card.dataset;

    // Basic trade information
    document.getElementById("reviewDate").textContent =
        data.date || "";

    document.getElementById("reviewInstrument").textContent =
        data.instrument || "No trade";

    document.getElementById("reviewDirection").textContent =
        data.direction || "-";

    document.getElementById("reviewPnl").textContent =
        data.pnl || "0";

    // Trade statistics
    document.getElementById("reviewEntry").textContent =
        data.entry || "-";

    document.getElementById("reviewExit").textContent =
        data.exit || "-";

    document.getElementById("reviewLots").textContent =
        data.lots || "-";

    document.getElementById("reviewAccount").textContent =
        data.account || "No account";

    // Journal information
    document.getElementById("reviewJournal").textContent =
        data.journal || "No journal entry.";

    document.getElementById("reviewEmotion").textContent =
        data.emotion || "Not recorded";

    document.getElementById("reviewSession").textContent =
        data.session || "Not recorded";

    // Strategy
    document.getElementById("reviewStrategy").textContent =
        data.strategy || "No strategy";

    const followedElement =
        document.getElementById("reviewFollowed");

    followedElement.textContent =
        data.followed === "Yes"
            ? "✓ Strategy followed"
            : "✕ Strategy not followed";

    // AI feedback
    const feedbackBox =
        document.getElementById("reviewFeedbackBox");

    const feedback =
        document.getElementById("reviewFeedback");

    if (data.feedback) {
        feedback.textContent = data.feedback;
        feedbackBox.classList.remove("hidden");
    } else {
        feedback.textContent = "";
        feedbackBox.classList.add("hidden");
    }

    // Chart
    const chart =
        document.getElementById("reviewChart");

    if (data.chart) {
        chart.src = data.chart;
        chart.classList.remove("hidden");
    } else {
        chart.src = "";
        chart.classList.add("hidden");
    }

    // Open modal
    modal.classList.remove("hidden");
    modal.classList.add("flex");

    // Prevent page scrolling
    document.body.classList.add("overflow-hidden");
}


function closeTradeReview() {
    const modal =
        document.getElementById("tradeReviewModal");

    modal.classList.add("hidden");
    modal.classList.remove("flex");

    document.body.classList.remove("overflow-hidden");
}


// Close when clicking outside the modal
document.addEventListener("DOMContentLoaded", function () {

    const modal =
        document.getElementById("tradeReviewModal");

    if (!modal) {
        return;
    }

    modal.addEventListener("click", function (event) {

        if (event.target === modal) {
            closeTradeReview();
        }

    });

});


// Close with Escape
document.addEventListener("keydown", function (event) {

    if (event.key === "Escape") {
        closeTradeReview();
    }

});