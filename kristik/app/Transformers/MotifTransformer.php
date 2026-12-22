<?php

namespace App\Transformers;

use App\Models\MyPattern;
use League\Fractal\TransformerAbstract;

class MotifTransformer extends TransformerAbstract
{
    /**
     * List of resources to automatically include
     *
     * @var array
     */
    protected $defaultIncludes = [
        'user'
    ];
    
    /**
     * List of resources possible to include
     *
     * @var array
     */
    protected $availableIncludes = [
        //
    ];
    
    /**
     * A Fractal transformer.
     *
     * @return array
     */
    public function transform(MyPattern $motif)
    {
        return [
            'id' => (int) $motif->id,
            'name' => $motif->name,
            'type' => $motif->type->type,
            'width' => $motif->width,
            'height' => $motif->height,
            'metadata' => json_decode($motif->meta),
            // 'metadata' => 'storage/' . $motif->url,
            'thumbnail' => 'storage/' . $motif->thumbnail_url,
            'created_at' => $motif->created_at,
            'updated_at' => $motif->updated_at,
        ];
    }

    public function includeUser(MyPattern $motif) {
        $user = $motif->user;

        return $this->item($user, new UserTransformer);
    }
}
