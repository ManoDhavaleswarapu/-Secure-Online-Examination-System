// =========================
// DISABLE COPY PASTE
// =========================

document.addEventListener(
"contextmenu",
function(e){
    e.preventDefault();
});


document.addEventListener(
"copy",
function(e){
    e.preventDefault();
});


document.addEventListener(
"paste",
function(e){
    e.preventDefault();
});


// =========================
// SEARCH RESULT TABLE
// =========================


let search =
document.getElementById("searchResult");


if(search){


search.addEventListener(
"keyup",
function(){


let value =
this.value.toLowerCase();



document
.querySelectorAll("tbody tr")
.forEach(function(row){



row.style.display =

row.innerText
.toLowerCase()
.includes(value)

?
""

:

"none";



});


});


}





// =========================
// QUESTION TYPE
// =========================


function changeType(){


let type =
document.getElementById("type").value;



let mcq =
document.getElementById("mcqOptions");


let desc =
document.getElementById("descriptionBox");



if(type=="description"){


mcq.style.display="none";

desc.style.display="block";


}

else{


mcq.style.display="block";

desc.style.display="none";


}


}





// =========================
// TAB SWITCH DETECTION
// =========================


document.addEventListener(

"visibilitychange",

function(){


if(document.hidden){

alert(
"Tab switching detected"
);


}


});