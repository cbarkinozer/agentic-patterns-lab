Unit: near_vector(near_vector: List[float], filters: Optional[Filter]=None, limit: int=10, return_metadata: Optional[MetadataQuery]=None) -> QueryResult
Class: MockQuery
Async: no
Purpose: Return eligible stored vector-search objects with optional distance metadata.

State (attributes of self the method reads or changes):
- self.collection._storage: ordered mapping - UUID keys to records containing properties and optional vector
- self._cosine_distance: callable - accepts query and stored vectors and returns distance
- self._serialize_properties: callable - converts included properties for the result

Dependencies (names from the module the method uses: functions, constants, imported objects):
- MetadataResult: object - supplies metadata.distance, default None
- QueryObject: object - holds uuid, properties, vector, metadata
- QueryResult: object - wraps the returned objects list

Rules:
- When filters is truthy, it calls filters.matches with each record's properties and excludes records with a false match.
- When properties.isDeleted is truthy, it returns no object for that record even when the filter matches.
- When both vectors are truthy for an included record, it calls self._cosine_distance with near_vector and the stored vector, even when return_metadata is false.
- When either vector is empty for an included record and return_metadata is truthy, it returns metadata.distance=1.0.
- When return_metadata is truthy, it returns included objects sorted by increasing metadata.distance, treating None as 1.0 and retaining storage order for ties.
- When return_metadata is false, it returns metadata.distance=None for every object and preserves storage order rather than similarity order.
- When objects are included, it calls self._serialize_properties with each included properties mapping and returns QueryObject values with those serialized properties, the storage UUID, and the stored vector or [] when missing.
- When all objects have been ordered, it returns QueryResult with objects sliced by [:limit], including Python's zero and negative limit behavior.

Properties (optional, only if true for ALL inputs in the domain):
none

Examples:
1. Given: storage order is a then b, both properties={}; vectors are [1] and [2]; cosine distances are 0.8 and 0.2; serialization is identity; metadata is requested
   Call: near_vector(near_vector=[1.0], return_metadata=metadata)
   Result: QueryResult with objects in order ["b", "a"] and distances [0.2, 0.8]
   Also: cosine distance called with ([1.0], [1]) and ([1.0], [2])
2. Given: same storage and distances as example 1; no metadata requested; serialization adds {"ok": True}
   Call: near_vector(near_vector=[1.0])
   Result: QueryResult with objects in order ["a", "b"], each metadata.distance=None and properties={"ok": True}
3. Given: storage contains a with properties={"keep": False}, b with properties={"keep": True, "isDeleted": True}, c with properties={"keep": True} and no vector; filter matches keep; serialization is identity
   Call: near_vector(near_vector=[], filters=filters, return_metadata=metadata)
   Result: QueryResult with only c, vector=[], metadata.distance=1.0
4. Given: storage order a,b,c with properties={} and no vectors; serialization is identity
   Call: near_vector(near_vector=[], limit=-1)
   Result: QueryResult with objects ["a", "b"]
5. Given: storage has a with properties={}; serialization is identity
   Call: near_vector(near_vector=[], limit=0)
   Result: QueryResult with objects=[]
6. Given: storage order a,b; both have properties={} and vector=[1]; cosine distance returns None then 1.0; metadata requested; serialization is identity
   Call: near_vector(near_vector=[1], return_metadata=metadata)
   Result: QueryResult with objects ["a", "b"] and distances [None, 1.0]
