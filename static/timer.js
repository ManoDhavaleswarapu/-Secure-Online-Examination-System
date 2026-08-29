let time = examDuration * 60;

function startTimer() {

    const timer = document.getElementById("timer");

    const interval = setInterval(function () {

        let minutes = Math.floor(time / 60);
        let seconds = time % 60;

        minutes = minutes < 10 ? "0" + minutes : minutes;
        seconds = seconds < 10 ? "0" + seconds : seconds;

        timer.innerHTML = minutes + ":" + seconds;

        time--;

        if (time < 0) {

            clearInterval(interval);

            alert("Time is over. Exam submitted automatically.");

            document.getElementById("examForm").submit();
        }

    }, 1000);

}

window.onload = startTimer;