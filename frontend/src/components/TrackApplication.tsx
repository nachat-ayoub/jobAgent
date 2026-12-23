import { Button } from "@/components/ui/button"
import { useMutation } from "@tanstack/react-query"
import { Link, useNavigate } from "react-router-dom"
import { application } from "@/lib/applications"
import { ProfileError } from "@/lib/profile"

function Failure({ error }: { error: Error }) {
  return (
    <p role="alert">
      {error instanceof ProfileError && error.status === 401 ? (
        <Link to="/profile">Unlock My profile</Link>
      ) : (
        error.message
      )}
    </p>
  )
}

export function TrackApplication({ job }: { job: string }) {
  const navigate = useNavigate()
  const start = useMutation({
    mutationFn: () => application<{ id: number }>("", { job_id: Number(job) }),
    onSuccess: (row) => navigate("/applications/" + row.id),
  })
  return (
    <>
      <Button disabled={start.isPending} onClick={() => start.mutate()}>
        Track application
      </Button>
      {start.error && <Failure error={start.error} />}
    </>
  )
}
