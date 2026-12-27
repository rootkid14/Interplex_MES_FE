import apiClient from "./client";

export const modelConfigAPI = {
  getAllModels: async () => {
    const response = await apiClient.get('/models/');
    return response.data;
  },

  getModelByNo: async (modelNo) => {
    const safeModelNo = encodeURIComponent(modelNo);
    const response = await apiClient.get(`/models/${safeModelNo}`);
    return response.data; 
  },

  createModel: async (payload) => {
    const response = await apiClient.post('/models/', payload);
    return response.data;
  },

  updateModelJson: async (modelNo, payload) => {
    const safeModelNo = encodeURIComponent(modelNo);
    const response = await apiClient.put(`/models/${safeModelNo}`, {
      type: payload.type || "Auto-Generated",
      jsonData: payload.jsonData,
      routingData: payload.routingData,
      updatedBy: payload.updatedBy // <--- BỔ SUNG DÒNG NÀY ĐỂ TRUYỀN USERNAME ĐI
    });
    return response.data;
  },

  // Atomically saves Config + marks exactly this (LogID, ModelNO) done.
  finishBOMChange: async (modelNo, payload) => {
    const safe = encodeURIComponent(modelNo);
    const response = await apiClient.post(`/models/${safe}/finish-bom-change`, payload);
    return response.data;
  },

  // Confirmation only: no ModelConfigs write, no Generate Rules.
  confirmNoConfigImpact: async (modelNo, payload) => {
    const safe = encodeURIComponent(modelNo);
    const response = await apiClient.post(`/models/${safe}/confirm-no-config-impact`, payload);
    return response.data;
  },

  // Manual review saves config only. It never updates the BOM Change queue.
  finishManualBomSync: async (modelNo, payload) => {
    const safe = encodeURIComponent(modelNo);
    const response = await apiClient.post(`/models/${safe}/manual-bom-sync`, payload);
    return response.data;
  },

  deleteModel: async (modelNo) => {
    const safeModelNo = encodeURIComponent(modelNo);
    const response = await apiClient.delete(`/models/${safeModelNo}`);
    return response.data;
  }
};