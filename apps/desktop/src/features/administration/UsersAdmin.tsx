import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import {
  Badge,
  Button,
  DataTable,
  Dialog,
  ErrorState,
  Field,
  Input,
  LoadingState,
  Panel,
  Select,
  toast,
} from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { useAuth } from "@/services/auth-store";
import { qk, useUsers } from "@/services/queries";
import type { Role, User } from "@/types/api";
import { formatDateTime } from "@/utilities/format";

function CreateUserDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("technician");
  const [error, setError] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () => api("/admin/users", { method: "POST", body: { username, display_name: displayName || username, password, role } }),
    onSuccess: () => {
      toast.ok("User created", username);
      void qc.invalidateQueries({ queryKey: qk.users });
      setUsername("");
      setDisplayName("");
      setPassword("");
      onClose();
    },
    onError: (e) => setError(errorMessage(e)),
  });
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Create user"
      description="Self-registration is disabled; administrators create accounts."
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={create.isPending} disabled={!username || password.length < 12} onClick={() => create.mutate()}>
            Create
          </Button>
        </>
      }
    >
      <div className="grid grid-cols-2 gap-3">
        <Field label="Username" required>
          {(p) => <Input {...p} autoComplete="off" value={username} onChange={(e) => setUsername(e.target.value)} />}
        </Field>
        <Field label="Display name">
          {(p) => <Input {...p} value={displayName} onChange={(e) => setDisplayName(e.target.value)} />}
        </Field>
        <Field label="Initial password" required hint="At least 12 characters">
          {(p) => <Input {...p} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />}
        </Field>
        <Field label="Role">
          {(p) => (
            <Select {...p} value={role} onChange={(e) => setRole(e.target.value as Role)}>
              <option value="technician">Technician</option>
              <option value="administrator">Administrator</option>
            </Select>
          )}
        </Field>
        {error && <ErrorState className="col-span-2" title={error} />}
      </div>
    </Dialog>
  );
}

export function UsersAdmin() {
  const qc = useQueryClient();
  const me = useAuth((s) => s.user);
  const users = useUsers();
  const [creating, setCreating] = useState(false);
  const update = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => api(`/admin/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => toast.ok("User updated"),
    onError: (e) => toast.error("Update failed", errorMessage(e)),
    onSettled: () => void qc.invalidateQueries({ queryKey: qk.users }),
  });
  return (
    <Panel
      title="Users"
      flush
      actions={
        <Button size="sm" variant="primary" icon={<Plus size={13} />} onClick={() => setCreating(true)}>
          Create user
        </Button>
      }
    >
      {users.isLoading ? (
        <LoadingState />
      ) : (
        <DataTable
          rows={users.data ?? []}
          rowKey={(u: User) => u.id}
          columns={[
            {
              key: "u",
              header: "User",
              cell: (u: User) => (
                <div className="py-1">
                  <div className="font-medium">{u.display_name}</div>
                  <div className="font-mono text-xs text-text-3">{u.username}</div>
                </div>
              ),
            },
            {
              key: "r",
              header: "Role",
              cell: (u: User) => (
                <Select
                  aria-label={`Role of ${u.username}`}
                  className="h-7 w-40 text-xs"
                  value={u.role}
                  disabled={u.id === me?.id}
                  onChange={(e) => update.mutate({ id: u.id, body: { role: e.target.value } })}
                >
                  <option value="technician">Technician</option>
                  <option value="administrator">Administrator</option>
                </Select>
              ),
            },
            { key: "s", header: "Status", cell: (u: User) => <Badge tone={u.is_active ? "ok" : "neutral"} dot>{u.is_active ? "Active" : "Disabled"}</Badge> },
            { key: "l", header: "Last sign-in", cell: (u: User) => <span className="text-xs text-text-2">{formatDateTime(u.last_login_at)}</span> },
            {
              key: "a",
              header: "",
              cell: (u: User) =>
                u.id === me?.id ? null : (
                  <div className="flex justify-end">
                    <Button size="sm" variant="ghost" onClick={() => update.mutate({ id: u.id, body: { is_active: !u.is_active } })}>
                      {u.is_active ? "Disable" : "Enable"}
                    </Button>
                  </div>
                ),
            },
          ]}
        />
      )}
      <CreateUserDialog open={creating} onClose={() => setCreating(false)} />
    </Panel>
  );
}
