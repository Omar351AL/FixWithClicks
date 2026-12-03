import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Gauge } from "lucide-react";
import { useTranslation } from "react-i18next";
import { SourceTag } from "@/components/domain";
import {
  Badge,
  Button,
  ErrorState,
  KeyValueList,
  LoadingState,
  PageHeader,
  Panel,
  toast,
} from "@/design-system";
import { api, errorMessage } from "@/services/api-client";
import { isAdministrator, useAuth } from "@/services/auth-store";
import { qk, useInstruments } from "@/services/queries";
import type { Instrument } from "@/types/api";
import { humanize } from "@/utilities/format";

function InstrumentPanel({ instrument, canManage }: { instrument: Instrument; canManage: boolean }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toggle = useMutation({
    mutationFn: (connect: boolean) =>
      api<Instrument>(`/instruments/${instrument.instrument_id}/${connect ? "connect" : "disconnect"}`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: qk.instruments });
      void qc.invalidateQueries({ queryKey: qk.status });
    },
    onError: (e) => toast.error("Instrument command failed", errorMessage(e)),
  });
  const notImplemented = instrument.driver_status === "not_implemented";
  const connected = instrument.connection_state === "connected";
  return (
    <Panel
      title={instrument.name}
      subtitle={<span className="font-mono">{instrument.instrument_id}</span>}
      actions={
        <>
          <SourceTag source={instrument.source_type} />
          <Badge tone={notImplemented ? "neutral" : connected ? "ok" : "warn"} dot>
            {notImplemented ? "Driver not implemented" : humanize(instrument.connection_state)}
          </Badge>
        </>
      }
    >
      <div className="flex gap-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-inset text-text-3">
          <Gauge size={18} />
        </div>
        <div className="min-w-0 flex-1">
          <KeyValueList
            items={[
              ["Manufacturer", instrument.manufacturer],
              ["Model", instrument.model],
              [t("instruments.transport"), <span className="font-mono text-xs">{instrument.transport}</span>],
              [t("instruments.firmware"), instrument.firmware_version],
              [t("instruments.remoteSelection"), instrument.remote_function_selection ? t("common.yes") : t("common.no")],
              [t("instruments.waveform"), instrument.waveform_capture ? t("common.yes") : t("common.no")],
              [
                t("instruments.functions"),
                instrument.functions.length ? (
                  <div className="flex flex-wrap gap-1">
                    {instrument.functions.map((f) => (
                      <Badge key={f}>{instrument.function_labels[f] ?? f}</Badge>
                    ))}
                  </div>
                ) : (
                  <span className="text-text-3">{t("instruments.noFunctions")}</span>
                ),
              ],
            ]}
          />
          <p className="mt-3 text-xs text-text-2">{instrument.notes}</p>
          {canManage && instrument.instrument_id === "sim-dmm-01" && (
            <div className="mt-3">
              <Button size="sm" loading={toggle.isPending} onClick={() => toggle.mutate(!connected)}>
                {connected ? t("instruments.disconnect") : t("instruments.connect")}
              </Button>
            </div>
          )}
        </div>
      </div>
    </Panel>
  );
}

export function InstrumentsPage() {
  const { t } = useTranslation();
  const instruments = useInstruments();
  const user = useAuth((s) => s.user);
  return (
    <div className="p-5">
      <PageHeader title={t("instruments.title")} description={t("instruments.description")} />
      {instruments.isLoading && <LoadingState />}
      {instruments.isError && <ErrorState title={errorMessage(instruments.error)} onRetry={() => void instruments.refetch()} />}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {(instruments.data ?? []).map((i) => (
          <InstrumentPanel key={i.instrument_id} instrument={i} canManage={isAdministrator(user)} />
        ))}
      </div>
    </div>
  );
}
