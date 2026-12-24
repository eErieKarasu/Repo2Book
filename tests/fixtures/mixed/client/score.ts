export async function check(score: number) {
  const res = await fetch("/grade?score=" + encodeURIComponent(String(score)));
  if (!res.ok) throw new Error("invalid score");
  return res.text();
}
