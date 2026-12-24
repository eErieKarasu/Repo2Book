package main
import ("fmt"; "net/http"; "strconv")

func grade(w http.ResponseWriter, r *http.Request) {
    score, err := strconv.Atoi(r.URL.Query().Get("score"))
    if err != nil { http.Error(w, "invalid", 400); return }
    if score >= 60 { fmt.Fprint(w, "pass"); return }
    fmt.Fprint(w, "fail")
}
func main() { http.HandleFunc("/grade", grade); http.ListenAndServe(":8080", nil) }
